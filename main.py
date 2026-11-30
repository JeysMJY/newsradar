"""Entry point: uvicorn main  →  http://127.0.0.1:8000"""
import asyncio, csv, io, json, multiprocessing, os, time
from contextlib import asynccontextmanager
from itertools import cycle, islice
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from database import db
from engine import parallel_runner as pr, sentiment_bert as sb
from services import trend_analyzer as ta
from services.rss_poller import Poller

BASE = Path(__file__).resolve().parent
PRESETS = [
    ("Antara Terkini", "https://www.antaranews.com/rss/terkini.xml"),
    ("Detik", "https://rss.detik.com/index.php/detikcom"),
    ("CNN Indonesia", "https://www.cnnindonesia.com/nasional/rss"),
    ("CNBC Indonesia", "https://www.cnbcindonesia.com/news/rss"),
    ("Republika", "https://www.republika.co.id/rss"),
    ("Tempo", "https://rss.tempo.co/"),
    ("Suara.com", "https://www.suara.com/rss"),
    ("Sindonews", "https://www.sindonews.com/feed"),
]
clients: set = set()

async def broadcast(event, data):
    msg = f"event: {event}\ndata: {json.dumps(data)}\n\n"
    for q in list(clients):
        q.put_nowait(msg)

poller = Poller(broadcast)

@asynccontextmanager
async def lifespan(app):
    db.init()
    if not db.query("SELECT 1 FROM sources LIMIT 1"):
        for n, u in PRESETS[:3]:
            db.execute("INSERT OR IGNORE INTO sources(name,url) VALUES(?,?)", (n, u))
    poller.start()
    yield
    pr.shutdown()

app = FastAPI(title="Radar Sentimen Berita", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

@app.get("/")
def index(): return FileResponse(BASE / "static" / "index.html")

@app.get("/api/state")
def state():
    return dict(status=poller.status(), presets=[dict(name=n, url=u) for n, u in PRESETS],
                sources=db.query("SELECT * FROM sources ORDER BY id"), summary=ta.summary())

@app.get("/api/articles")
def articles(limit: int = 60):
    return db.query("SELECT id,title,url,source,published_ts,label,score FROM articles ORDER BY published_ts DESC LIMIT ?", (min(limit, 300),))

class Control(BaseModel):
    live: Optional[bool] = None
    interval: Optional[int] = None
    mode: Optional[str] = None
    workers: Optional[int] = None

@app.post("/api/control")
async def control(c: Control):
    if c.interval is not None: poller.interval = max(10, min(3600, c.interval))
    if c.mode in ("sisd", "mimd"): poller.mode = c.mode
    if c.workers is not None: poller.workers = max(1, min(os.cpu_count() or 2, c.workers))
    turned_on = c.live is True and not poller.live
    if c.live is not None: poller.live = c.live
    poller.poke(now=turned_on)
    await broadcast("status", poller.status())
    return poller.status()

@app.post("/api/poll-now")
async def poll_now():
    poller.poke(now=True)
    return {"ok": True}

class Source(BaseModel):
    name: str
    url: str

@app.post("/api/sources")
def add_source(s: Source):
    if not s.url.startswith(("http://", "https://")):
        raise HTTPException(400, "URL harus diawali http:// atau https://")
    db.execute("INSERT OR IGNORE INTO sources(name,url) VALUES(?,?)", (s.name.strip() or s.url, s.url.strip()))
    return db.query("SELECT * FROM sources ORDER BY id")

@app.delete("/api/sources/{sid}")
def del_source(sid: int):
    db.execute("DELETE FROM sources WHERE id=?", (sid,))
    return db.query("SELECT * FROM sources ORDER BY id")

class Bench(BaseModel):
    n: int = 48
    workers: int = 4

@app.post("/api/benchmark")
async def benchmark(b: Bench):
    rows = db.query("SELECT title,summary FROM articles ORDER BY id DESC LIMIT ?", (b.n,))
    if not rows:
        return JSONResponse({"error": "Belum ada artikel. Ambil artikel dulu."}, status_code=400)
    w = max(2, min(os.cpu_count() or 2, b.workers))
    n = max(8, min(b.n, 300))
    texts = list(islice(cycle(sb.build_text(r["title"], r["summary"]) for r in rows), n))  # diulang jika artikel < n
    async with poller.compute_lock:
        _, t1 = await asyncio.to_thread(pr.run_sisd, texts)
        _, t2 = await asyncio.to_thread(pr.run_mimd, texts, w)
    db.log_benchmark("benchmark", "sisd", 1, n, t1)
    db.log_benchmark("benchmark", "mimd", w, n, t2)
    await broadcast("summary", ta.summary())
    return dict(n=n, workers=w, sisd=t1, mimd=t2, speedup=round(t1 / t2, 2) if t2 else None)

@app.get("/api/stream")
async def stream(request: Request):
    q: asyncio.Queue = asyncio.Queue()
    clients.add(q)
    async def gen():
        try:
            yield "retry: 3000\n\n"
            while True:
                try:
                    yield await asyncio.wait_for(q.get(), 15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            clients.discard(q)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

@app.get("/api/export")
def export(fmt: str = "csv", day: str = ""):
    day = day or ta.today()
    rows = db.query("SELECT published_ts,source,title,label,score,url FROM articles WHERE day=? ORDER BY published_ts", (day,))
    head = ["Waktu", "Sumber", "Judul", "Sentimen", "Confidence", "URL"]
    data = [[time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["published_ts"])), r["source"], r["title"],
             r["label"], round(r["score"], 4), r["url"]] for r in rows]
    if fmt == "xlsx":
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = "Ringkasan"
        s = ta.stats(day)
        for line in [["Tanggal", day], ["Total", s["total"]], ["Positif", s["pos"]], ["Netral", s["neu"]],
                     ["Negatif", s["neg"]], ["Indeks Sentimen", s["index"]]]:
            ws.append(line)
        ws2 = wb.create_sheet("Artikel"); ws2.append(head)
        for r in data: ws2.append(r)
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                 headers={"Content-Disposition": f"attachment; filename=laporan_{day}.xlsx"})
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(head); w.writerows(data)
    return StreamingResponse(iter(["\ufeff" + buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=laporan_{day}.csv"})

if __name__ == "__main__":
    multiprocessing.freeze_support()  # wajib untuk Windows/spawn
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)

"""Polling RSS berkala (asyncio), deduplikasi, analisis SISD/MIMD, dan siaran real-time."""
import asyncio, calendar, html, os, re, time
import feedparser
from database import db
from engine import parallel_runner as pr, sentiment_bert as sb
from services import trend_analyzer as ta

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

class Poller:
    def __init__(self, broadcast):
        self.broadcast = broadcast
        self.live, self.interval = False, 60
        self.mode, self.workers = "mimd", min(4, os.cpu_count() or 2)
        self.busy, self.last_run, self.last_new, self.last_error = False, None, 0, None
        self.compute_lock = asyncio.Lock()
        self._wake, self._now, self._task = asyncio.Event(), False, None

    def status(self):
        return dict(live=self.live, interval=self.interval, mode=self.mode, workers=self.workers, busy=self.busy,
                    last_run=self.last_run, last_new=self.last_new, last_error=self.last_error,
                    cpu_count=os.cpu_count() or 2)

    def start(self):
        self._task = asyncio.create_task(self._loop())

    def poke(self, now=False):
        self._now = self._now or now
        self._wake.set()

    async def _loop(self):
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), self.interval if self.live else None)
                self._wake.clear()
                if not self._now:
                    continue
                self._now = False
            except asyncio.TimeoutError:
                pass
            await self.poll_once()

    @staticmethod
    def _fetch(src):
        try:
            d = feedparser.parse(src["url"], agent="Mozilla/5.0 NewsRadar/1.0")
        except Exception:
            return []
        out = []
        for e in d.entries[:30]:
            title, link = clean(e.get("title")), e.get("link", "")
            if not title:
                continue
            t = e.get("published_parsed") or e.get("updated_parsed")
            ts = min(calendar.timegm(t), time.time()) if t else time.time()
            out.append(dict(guid=e.get("id") or link or title, url=link, title=title,
                            summary=clean(e.get("summary"))[:400], source=src["name"], ts=ts))
        return out

    async def poll_once(self):
        if self.busy:
            return
        self.busy, self.last_error = True, None
        await self.broadcast("status", self.status())
        try:
            sources = db.query("SELECT * FROM sources WHERE enabled=1")
            feeds = await asyncio.gather(*[asyncio.to_thread(self._fetch, s) for s in sources])
            new, seen = [], set()
            for items in feeds:
                for a in items:
                    if a["guid"] not in seen and not db.article_exists(a["guid"], a["url"]):
                        seen.add(a["guid"]); new.append(a)
            self.last_new = len(new)
            if new:
                await self._analyze(sorted(new, key=lambda a: a["ts"]))
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
        finally:
            self.busy, self.last_run = False, time.time()
            await self.broadcast("status", self.status())

    async def _analyze(self, items):
        texts = [sb.build_text(a["title"], a["summary"]) for a in items]
        async with self.compute_lock:
            if self.mode == "mimd" and self.workers > 1:
                res, sec = await asyncio.to_thread(pr.run_mimd, texts, self.workers)
                mode, w = "mimd", self.workers
            else:
                res, sec = await asyncio.to_thread(pr.run_sisd, texts)
                mode, w = "sisd", 1
        db.log_benchmark("poll", mode, w, len(texts), sec)
        days = set()
        for a, (label, score) in zip(items, res):
            row = db.insert_article(a, label, score)
            if row:
                days.add(row["day"])
                await self.broadcast("article", row)
        for d in days:
            ta.update_daily(d)
        await self.broadcast("summary", ta.summary())

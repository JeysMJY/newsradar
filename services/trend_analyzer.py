"""Indeks sentimen harian, moving average per jam, day-over-day, dan kata kunci pemicu."""
import re, time
from collections import Counter
from database import db

STOP = set("""yang dan di ke dari untuk dengan pada ini itu juga akan atau dalam adalah tidak oleh karena sebagai telah
sudah ada bisa dapat para saat hingga lebih serta antara agar kami kita mereka dia saya anda hari tahun bulan baru kata
ujar kepada terhadap setelah sebelum menjadi masih sedang banyak secara namun tetapi yaitu yakni lalu kembali usai tak
jadi bahwa ketika sampai seperti dua tiga satu pun lagi hanya semua setiap berita video foto baca selengkapnya more read
detik news antara kompas cnn indonesia jakarta com https http www ribu juta miliar persen""".split())

def today(): return time.strftime("%Y-%m-%d")
def yesterday(): return time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))

def stats(day):
    c = {r["label"]: r["c"] for r in db.query("SELECT label, COUNT(*) c FROM articles WHERE day=? GROUP BY label", (day,))}
    pos, neu, neg = c.get("positive", 0), c.get("neutral", 0), c.get("negative", 0)
    total = pos + neu + neg
    p = lambda x: round(x / total * 100, 1) if total else 0.0
    return dict(date=day, pos=pos, neu=neu, neg=neg, total=total,
                pct=dict(pos=p(pos), neu=p(neu), neg=p(neg)),
                index=round((pos - neg) / total * 100, 1) if total else 0.0)

def update_daily(day):
    db.save_daily(stats(day))

def hourly(day):
    h = [[0, 0, 0] for _ in range(24)]  # pos, neg, total
    for r in db.query("SELECT hour,label,COUNT(*) c FROM articles WHERE day=? GROUP BY hour,label", (day,)):
        x = h[r["hour"]]; x[2] += r["c"]
        if r["label"] == "positive": x[0] += r["c"]
        elif r["label"] == "negative": x[1] += r["c"]
    idx = [round((p - n) / t * 100, 1) if t else None for p, n, t in h]
    ma = []
    for i in range(24):  # moving average 3 jam, dibobot jumlah artikel
        w = h[max(0, i - 2):i + 1]
        P, N, T = sum(x[0] for x in w), sum(x[1] for x in w), sum(x[2] for x in w)
        ma.append(round((P - N) / T * 100, 1) if T else None)
    return idx, ma

def keywords(day, label, k=10):
    cnt = Counter()
    for r in db.query("SELECT title, summary FROM articles WHERE day=? AND label=?", (day, label)):
        words = {w for w in re.findall(r"[a-zA-Z]{4,}", f"{r['title']} {r['summary']}".lower()) if w not in STOP}
        cnt.update(words)
    return cnt.most_common(k)

def status_of(idx, total):
    if total == 0:
        return dict(key="neutral", title="Tren Berita Hari Ini: BELUM ADA DATA", desc="Aktifkan Live Monitoring atau klik Ambil sekarang.")
    if idx > 15:
        return dict(key="positive", title="Tren Berita Hari Ini: BAGUS / POSITIF", desc="didominasi kabar baik atau optimis")
    if idx < -15:
        return dict(key="negative", title="Tren Berita Hari Ini: KURANG BAGUS / NEGATIF", desc="didominasi kabar buruk atau krisis")
    return dict(key="neutral", title="Tren Berita Hari Ini: STABIL / NETRAL", desc="pemberitaan seimbang atau informatif netral")

def benchmark_info():
    rows = db.query("SELECT * FROM benchmarks WHERE kind='benchmark' ORDER BY id DESC LIMIT 40")
    sisd = next((r for r in rows if r["mode"] == "sisd"), None)
    mimd = next((r for r in rows if r["mode"] == "mimd"), None)
    sp = round(sisd["seconds"] / mimd["seconds"], 2) if sisd and mimd and mimd["seconds"] else None
    return dict(sisd=sisd, mimd=mimd, speedup=sp)

def summary():
    t, y = stats(today()), stats(yesterday())
    st = status_of(t["index"], t["total"])
    kw = dict(positive=keywords(t["date"], "positive"), negative=keywords(t["date"], "negative"))
    dod = None
    if y["total"] and t["total"]:
        dp = round(t["pct"]["pos"] - y["pct"]["pos"], 1)
        dn = round(t["pct"]["neg"] - y["pct"]["neg"], 1)
        di = round(t["index"] - y["index"], 1)
        d = "Membaik" if di > 5 else "Memburuk" if di < -5 else "Stabil"
        word = lambda v: "naik" if v > 0 else "turun" if v < 0 else "tetap"
        dod = dict(direction=d, delta_pos=dp, delta_neg=dn, delta_index=di,
                   text=f"{d}: sentimen positif {word(dp)} {dp:+.1f} poin persen dan negatif {word(dn)} {dn:+.1f} poin persen dibanding kemarin (indeks {di:+.1f}).")
    concl = ""
    if t["total"]:
        concl = f"Dari {t['total']} artikel hari ini: {t['pos']} positif, {t['neu']} netral, {t['neg']} negatif — {st['desc']}."
        top_p = ", ".join(w for w, _ in kw["positive"][:3]); top_n = ", ".join(w for w, _ in kw["negative"][:3])
        if top_p: concl += f" Topik positif: {top_p}."
        if top_n: concl += f" Topik negatif: {top_n}."
    ti, tm = hourly(t["date"]); yi, _ = hourly(y["date"])
    return dict(today=t, yesterday=y, status=st, dod=dod, keywords=kw, conclusion=concl,
                hourly=dict(labels=[f"{h:02d}:00" for h in range(24)], today=ti, yesterday=yi, ma=tm),
                benchmark=benchmark_info())

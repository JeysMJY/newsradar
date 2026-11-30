"""SISD (1 core, sekuensial) vs MIMD (ProcessPoolExecutor, banyak proses)."""
import time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from engine import sentiment_bert as sb

_pools = {}

def run_sisd(texts):
    sb.init_worker()  # muat model dulu agar waktu load tidak ikut terhitung
    t0 = time.perf_counter()
    res = sb.predict_batch(texts)
    return res, time.perf_counter() - t0

def _get_pool(workers):
    pool = _pools.get(workers)
    if pool is None:
        pool = ProcessPoolExecutor(max_workers=workers, initializer=sb.init_worker)
        _pools[workers] = pool
        list(pool.map(sb.predict_batch, [["pemanasan"]] * (workers * 2)))  # warm-up semua worker
    return pool

def run_mimd(texts, workers):
    pool = _get_pool(workers)
    size = max(1, -(-len(texts) // (workers * 3)))
    chunks = [texts[i:i + size] for i in range(0, len(texts), size)]
    t0 = time.perf_counter()
    try:
        parts = list(pool.map(sb.predict_batch, chunks))
    except BrokenProcessPool:
        _pools.pop(workers, None)
        raise
    return [r for p in parts for r in p], time.perf_counter() - t0

def shutdown():
    for p in _pools.values():
        p.shutdown(wait=False, cancel_futures=True)
    _pools.clear()

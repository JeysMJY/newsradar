"""Model RoBERTa sentimen Indonesia. Model dimuat sekali per proses (lazy)."""
MODEL_NAME = "w11wo/indonesian-roberta-base-sentiment-classifier"
_pipe = None
_MAP = {"positive": "positive", "neutral": "neutral", "negative": "negative",
        "label_0": "positive", "label_1": "neutral", "label_2": "negative"}

def build_text(title, summary):
    return f"{title}. {summary}"[:500]

def _load():
    global _pipe
    if _pipe is None:
        import torch
        torch.set_num_threads(1)  # 1 thread per proses: hemat RAM, tanpa rebutan core
        from transformers import pipeline
        _pipe = pipeline("text-classification", model=MODEL_NAME, tokenizer=MODEL_NAME, device=-1)
    return _pipe

def init_worker():
    """Dipakai sebagai `initializer` ProcessPoolExecutor."""
    _load()

def predict_batch(texts):
    """Perulangan standar: satu instruksi, satu data per iterasi."""
    pipe = _load()
    out = []
    for t in texts:
        r = pipe([t], truncation=True, max_length=128)[0]
        out.append((_MAP.get(r["label"].lower(), "neutral"), float(r["score"])))
    return out

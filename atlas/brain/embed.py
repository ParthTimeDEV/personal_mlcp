"""Runs a small pre-trained English sentence-embedding model on the CPU.

Owner: Nikhil. Sachi's scorer and training call `embed`; nothing here decides what is a good fact.

    embed(texts)      -> float32 array (n, dim), L2-normalised, same order as the input
    model_info()      -> {"name", "licence", "dimension", "runtime"}
    use_backend(name) -> "real" (default) or "hashing" (deterministic offline stand-in, tests only)

The real model is `sentence-transformers/all-MiniLM-L6-v2` (Apache-2.0), run with ONNX Runtime. The ONNX file and the tokenizer are
downloaded on first use into the library's own cache (a model, not data). If they cannot be loaded, `EmbeddingUnavailable` is raised:
fake or empty vectors are never returned by the real backend.

    python -m atlas.brain.embed --benchmark
"""
from __future__ import annotations

import hashlib
import re
import sys
import time
import warnings
from typing import Optional

import numpy as np

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_LICENCE = "Apache-2.0"
ONNX_FILE = "onnx/model.onnx"
MAX_TOKENS = 128          # facts are at most 400 characters; 128 tokens is plenty and keeps the CPU time down
HASH_DIM = 384            # same width as the real model, so code written against the stand-in has the right shape
HASH_NAME = "hashing (test only)"


class EmbeddingUnavailable(RuntimeError):
    """The embedding model cannot be loaded. Callers must stop; there is no silent substitute."""


_backend = "real"
_session = None
_tokenizer = None
_warned = False


def use_backend(name: str) -> None:
    """Choose "real" (default) or "hashing" (offline stand-in for tests and early plumbing)."""
    global _backend
    if name not in ("real", "hashing"):
        raise ValueError(f'unknown backend {name!r}; use "real" or "hashing"')
    _backend = name


def model_info() -> dict:
    if _backend == "hashing":
        return {"name": HASH_NAME, "licence": "n/a", "dimension": HASH_DIM, "runtime": "numpy"}
    return {"name": MODEL_NAME, "licence": MODEL_LICENCE, "dimension": 384, "runtime": "onnxruntime (CPU)"}


def _normalise(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return (vectors / np.maximum(norms, 1e-12)).astype(np.float32)


# ---------- the test stand-in ----------

def _hashing(texts: list[str]) -> np.ndarray:
    global _warned
    if not _warned:
        warnings.warn("embed: the hashing test backend is on; these vectors are NOT from the real model", stacklevel=3)
        print("WARNING: embed is using the hashing test backend, not the real model.", file=sys.stderr)
        _warned = True
    out = np.zeros((len(texts), HASH_DIM), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.sha1(word.encode("utf-8")).digest()
            out[row, int.from_bytes(digest[:4], "big") % HASH_DIM] += 1.0 if digest[4] % 2 else -1.0
    return _normalise(out)


# ---------- the real model ----------

def _load():
    global _session, _tokenizer
    if _session is not None:
        return
    try:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        model_path = hf_hub_download(MODEL_NAME, ONNX_FILE)
        tokenizer_path = hf_hub_download(MODEL_NAME, "tokenizer.json")
        options = ort.SessionOptions()
        options.log_severity_level = 3
        session = ort.InferenceSession(model_path, sess_options=options, providers=["CPUExecutionProvider"])
        tokenizer = Tokenizer.from_file(tokenizer_path)
        tokenizer.enable_truncation(max_length=MAX_TOKENS)
        tokenizer.enable_padding(length=None)
    except Exception as exc:  # any failure here means there is no model; say so, never fake it
        raise EmbeddingUnavailable(f"cannot load {MODEL_NAME}: {type(exc).__name__}: {exc}") from exc
    _session, _tokenizer = session, tokenizer


def _real(texts: list[str], batch_size: int) -> np.ndarray:
    _load()
    names = {i.name for i in _session.get_inputs()}
    chunks = []
    for start in range(0, len(texts), batch_size):
        encoded = _tokenizer.encode_batch(texts[start:start + batch_size])
        ids = np.array([e.ids for e in encoded], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in names:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = _session.run(None, feed)[0]                      # (batch, tokens, dim)
        weights = mask[:, :, None].astype(np.float32)
        chunks.append((hidden * weights).sum(axis=1) / np.maximum(weights.sum(axis=1), 1e-9))   # mean pooling
    return _normalise(np.vstack(chunks))


def embed(texts: list[str], batch_size: int = 64) -> np.ndarray:
    """Unit-length float32 vectors, one row per text, in the order given."""
    if not isinstance(texts, (list, tuple)) or any(not isinstance(t, str) for t in texts):
        raise TypeError("embed expects a list of strings")
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    if not texts:
        return np.zeros((0, model_info()["dimension"]), dtype=np.float32)
    texts = [t if t.strip() else "." for t in texts]               # an empty string would give an empty token list
    return _hashing(list(texts)) if _backend == "hashing" else _real(list(texts), batch_size)


# ---------- benchmark ----------

def benchmark(count: int = 3000, sentences: Optional[list[str]] = None) -> dict:
    """Load time, sentences per second and memory on `count` sentences (real ones from tools/label/pool.js if present)."""
    import psutil

    if sentences is None:
        import json
        from pathlib import Path

        js = Path(__file__).resolve().parents[2] / "tools" / "label" / "pool.js"
        base = [i["text"] for i in json.loads(js.read_text(encoding="utf-8").split("window.POOL = ", 1)[1].rstrip().rstrip(";"))["items"]]
        sentences = (base * (count // max(len(base), 1) + 1))[:count]
    process = psutil.Process()
    t0 = time.perf_counter()
    _load()
    load_seconds = time.perf_counter() - t0
    t1 = time.perf_counter()
    vectors = embed(sentences)
    run_seconds = time.perf_counter() - t1
    return {"model": MODEL_NAME, "sentences": len(sentences), "load_seconds": round(load_seconds, 2),
            "run_seconds": round(run_seconds, 2), "sentences_per_second": round(len(sentences) / run_seconds, 1),
            "memory_mb": round(process.memory_info().rss / 1e6), "dimension": int(vectors.shape[1])}


if __name__ == "__main__":
    if "--benchmark" in sys.argv:
        for key, value in benchmark().items():
            print(f"{key}: {value}")
    else:
        print(__doc__)

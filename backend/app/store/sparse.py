"""Keyword (BM25-style) sparse vectors, computed locally with no model download.

Documents get BM25 term-frequency weights; Qdrant applies IDF at query time
(`Modifier.IDF`), so the combination scores like classic BM25. This catches exact
terms that dense embeddings blur: product codes, names, years, table values.
"""
import re
import zlib

from qdrant_client import models

K1, B, AVG_LEN = 1.2, 0.75, 150

STOPWORDS = set("""a an and are as at be but by for from has have he her his i in is it its of on or our
she that the their them they this to was we were what when where which who why will with you your
does did do how can could should would about into than then there these those so if not no""".split())

_TOKEN = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*%?")


def tokenize(text: str) -> list[str]:
    out = []
    for t in _TOKEN.findall(text.lower()):
        if t in STOPWORDS:
            continue
        if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):   # crude plural folding
            t = t[:-1]
        out.append(t)
    return out


def _idx(token: str) -> int:
    return zlib.crc32(token.encode()) & 0x7FFFFFFF


def _to_sparse(weights: dict[int, float]) -> models.SparseVector:
    items = sorted(weights.items())
    return models.SparseVector(indices=[i for i, _ in items], values=[v for _, v in items])


def encode_document(text: str) -> models.SparseVector:
    tokens = tokenize(text)
    tf: dict[int, int] = {}
    for t in tokens:
        tf[_idx(t)] = tf.get(_idx(t), 0) + 1
    norm = 1 - B + B * len(tokens) / AVG_LEN
    return _to_sparse({i: f * (K1 + 1) / (f + K1 * norm) for i, f in tf.items()})


def encode_query(text: str) -> models.SparseVector:
    return _to_sparse({_idx(t): 1.0 for t in set(tokenize(text))})

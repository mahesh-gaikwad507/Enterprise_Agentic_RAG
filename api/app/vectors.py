"""Embeddings (local CPU model) and Qdrant. Every query filters by tenant and role."""
import os
from functools import lru_cache

import httpx

MODEL = "BAAI/bge-small-en-v1.5"
SIZE = 384
COLLECTION = "/collections/chunks"


@lru_cache(maxsize=1)
def _model():
    from fastembed import TextEmbedding  # heavy, so loaded on first use

    return TextEmbedding(MODEL, cache_dir=os.environ.get("MODEL_DIR", "/opt/models"),
                         local_files_only=True)


def embed_passages(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in _model().embed(texts, batch_size=8)]


def embed_query(text: str) -> list[float]:
    return next(iter(_model().query_embed(text))).tolist()


def _call(method: str, path: str, **body):
    url = os.environ.get("QDRANT_URL", "http://qdrant:6333")
    headers = {"api-key": os.environ.get("QDRANT_API_KEY", "")}
    with httpx.Client(base_url=url, headers=headers, timeout=15) as client:
        reply = client.request(method, path, json=body or None)
        reply.raise_for_status()
        return reply.json()["result"]


def ensure_collection() -> None:
    if not _call("GET", f"{COLLECTION}/exists")["exists"]:
        _call("PUT", COLLECTION, vectors={"size": SIZE, "distance": "Cosine"})
        for field in ("tenant_id", "allowed_roles", "document_id"):
            _call("PUT", f"{COLLECTION}/index", field_name=field, field_schema="keyword")


def replace_document(document_id: str, points: list[dict]) -> None:
    _call("POST", f"{COLLECTION}/points/delete?wait=true",
          filter={"must": [{"key": "document_id", "match": {"value": document_id}}]})
    for start in range(0, len(points), 100):
        _call("PUT", f"{COLLECTION}/points?wait=true", points=points[start:start + 100])


def search(vector: list[float], tenant_id: str, roles: list[str], limit: int = 20) -> list[str]:
    if not roles:
        return []
    result = _call("POST", f"{COLLECTION}/points/query", query=vector, limit=limit, filter={"must": [
        {"key": "tenant_id", "match": {"value": tenant_id}},
        {"key": "allowed_roles", "match": {"any": roles}}]})
    return [str(point["id"]) for point in result["points"]]


def fuse(*rankings: list[str], k: int = 60) -> list[str]:
    """Reciprocal rank fusion."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0) + 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)

import pytest

from app import main, vectors
from test_api import ACME, KEY, client, token


def test_fusion_prefers_items_found_twice():
    assert vectors.fuse(["a", "b"], ["b", "c"])[0] == "b"


def test_no_roles_means_no_vector_search():
    assert vectors.search([0.0], ACME, []) == []


def test_search_filters_use_token_identity(monkeypatch):
    seen = []

    async def nothing(*args):
        return None

    async def keyword(url, tenant, roles, question):
        seen.append((tenant, roles))
        return ["k"]

    async def fetch(url, tenant, roles, ids):
        seen.append((tenant, roles, ids))
        return []

    monkeypatch.setattr(main, "signing_key", lambda t: KEY.public_key())
    monkeypatch.setattr(main.db, "record_audit", nothing)
    monkeypatch.setattr(main.db, "keyword_search", keyword)
    monkeypatch.setattr(main.db, "fetch_chunks", fetch)
    monkeypatch.setattr(main.vectors, "embed_query", lambda q: [0.0])
    monkeypatch.setattr(main.vectors, "search", lambda v, t, r: seen.append((t, r)) or ["s"])
    reply = client.post("/api/v1/search", json={"question": "leave"}, headers=token())
    assert reply.status_code == 200
    assert all(entry[:2] == (ACME, ["employee"]) for entry in seen) and len(seen) == 3


@pytest.mark.parametrize("body", [{"question": ""}, {"question": "x", "tenant_id": "y"}])
def test_search_rejects_bad_input(monkeypatch, body):
    monkeypatch.setattr(main, "signing_key", lambda t: KEY.public_key())
    assert client.post("/api/v1/search", json=body, headers=token()).status_code == 422

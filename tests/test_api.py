import os
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

os.environ["LITELLM_MASTER_KEY"] = "test-secret-key"
from app import main  # noqa: E402

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ACME = "11111111-1111-4111-8111-111111111111"
GLOBEX = "22222222-2222-4222-8222-222222222222"
client = TestClient(main.app)


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    monkeypatch.setattr(main, "signing_key", lambda token: KEY.public_key())


EVIDENCE = [{"document_id": "d", "chunk_id": "c", "filename": "p.txt", "page": None,
             "content": "Leave is 24 days."}]


@pytest.fixture(autouse=True)
def evidence(monkeypatch):
    async def retrieve(*args):
        return list(EVIDENCE)

    monkeypatch.setattr(main, "retrieve", retrieve)
    monkeypatch.setattr(main.answering, "select", lambda question, chunks: chunks)


@pytest.fixture(autouse=True)
def audit(monkeypatch):
    events = []

    async def record(url, *event):
        events.append(event)

    monkeypatch.setattr(main.db, "record_audit", record)
    return events


def token(key=KEY, **changes):
    claims = {"sub": "u1", "tenant_id": ACME, "iss": main.settings.keycloak_issuer,
              "aud": main.settings.keycloak_audience, "exp": time.time() + 60,
              "realm_access": {"roles": ["employee"]}} | changes
    return {"Authorization": "Bearer " + jwt.encode(
        {k: v for k, v in claims.items() if v is not None}, key, algorithm="RS256")}


def fake_gateway(monkeypatch, handler):
    monkeypatch.setattr(main, "gateway", lambda: httpx.AsyncClient(
        base_url="http://gw", transport=httpx.MockTransport(handler)))


def ok_reply(request):
    return httpx.Response(200, json={"choices": [{"message": {"content": "hello [S1]"}}]})


def ask(headers, **body):
    return client.post("/api/v1/chat", json={"question": "hi"} | body, headers=headers)


def test_live():
    assert client.get("/health/live").status_code == 200


def test_tenant_comes_from_token():
    assert client.get("/api/v1/me", headers=token()).json()["tenant_id"] == ACME


@pytest.mark.parametrize("headers", [
    {}, {"Authorization": "Bearer junk"}, token(key=OTHER), token(exp=time.time() - 5),
    token(aud="other"), token(iss="http://evil"), token(exp=None),
    token(nbf=time.time() + 300),
])
def test_bad_tokens_rejected(headers):
    reply = ask(headers)
    assert reply.status_code == 401
    assert reply.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


def test_missing_tenant_denied():
    assert ask(token(tenant_id=None)).status_code == 403
    assert ask(token(tenant_id="acme")).status_code == 403


def test_audit_uses_token_tenant(monkeypatch, audit):
    fake_gateway(monkeypatch, ok_reply)
    ask(token())
    assert audit[0][:3] == (ACME, "u1", "chat.requested")


@pytest.mark.parametrize("failure,status", [(OSError, 503), (LookupError, 403)])
def test_no_model_call_without_audit(monkeypatch, failure, status):
    calls = []

    async def broken(*args):
        raise failure("x")

    monkeypatch.setattr(main.db, "record_audit", broken)
    fake_gateway(monkeypatch, lambda r: calls.append(r) or ok_reply(r))
    assert ask(token()).status_code == status
    assert not calls


def test_body_cannot_set_tenant(monkeypatch):
    fake_gateway(monkeypatch, ok_reply)
    assert ask(token(), tenant_id=GLOBEX).status_code == 422


def test_chat_passes_through_gateway(monkeypatch):
    fake_gateway(monkeypatch, ok_reply)
    assert ask(token()).json()["answer"] == "hello [S1]"


def down(request):
    raise httpx.ConnectError("secret detail test-secret-key")


@pytest.mark.parametrize("handler,status,code", [
    (down, 503, "MODEL_PROVIDER_UNAVAILABLE"),
    (lambda r: httpx.Response(500, text="provider trace"), 503, "MODEL_PROVIDER_UNAVAILABLE"),
    (lambda r: httpx.Response(200, json={}), 503, "MODEL_PROVIDER_UNAVAILABLE"),
    (lambda r: httpx.Response(429), 429, "RATE_LIMITED"),
])
def test_provider_failure_is_safe(monkeypatch, handler, status, code):
    fake_gateway(monkeypatch, handler)
    reply = ask(token())
    assert (reply.status_code, reply.json()["error"]["code"]) == (status, code)
    assert "trace" not in reply.text and "test-secret-key" not in reply.text


def test_spans_show_the_path_without_content(monkeypatch):
    exporter = InMemorySpanExporter()
    main.tracing.provider.add_span_processor(SimpleSpanProcessor(exporter))
    fake_gateway(monkeypatch, down)
    headers = token()
    ask(headers, question="private question")
    spans = {s.name: s for s in exporter.get_finished_spans()}
    root = spans["http.request"]
    assert root.attributes["route"] == "/api/v1/chat"
    assert root.attributes["status"] == 503
    for name in ("audit.write", "model.call"):
        assert spans[name].parent.span_id == root.context.span_id
    dumped = "".join(s.to_json() for s in spans.values())
    for secret in ("test-secret-key", headers["Authorization"][7:], "private question"):
        assert secret not in dumped


def test_logs_hold_no_secrets(monkeypatch, caplog):
    fake_gateway(monkeypatch, down)
    headers = token()
    with caplog.at_level("INFO"):
        ask(headers, question="private question")
    assert caplog.text
    for secret in ("test-secret-key", headers["Authorization"][7:], "private question"):
        assert secret not in caplog.text

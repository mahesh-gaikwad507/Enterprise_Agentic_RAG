import io
import zipfile

import pytest

from app import documents, main
from test_api import ACME, KEY, client, token


def roles(*names):
    return token(realm_access={"roles": list(names)})


@pytest.fixture(autouse=True)
def fakes(monkeypatch, tmp_path):
    saved = []

    async def insert(url, tenant, actor, request_id, doc):
        saved.append((tenant, doc))

    async def visible(url, tenant, user_roles, document_id=None):
        return []

    monkeypatch.setattr(main, "signing_key", lambda t: KEY.public_key())
    monkeypatch.setattr(main.db, "insert_document", insert)
    monkeypatch.setattr(main.db, "visible_documents", visible)
    monkeypatch.setattr(main.settings, "file_root", str(tmp_path))
    return saved


def upload(headers, name="policy.txt", data=b"Leave is 24 days.", access="employee"):
    return client.post("/api/v1/documents", headers=headers,
                       files={"file": (name, data)}, data={"access": access})


def test_upload_uses_token_tenant_and_safe_path(fakes, tmp_path):
    assert upload(roles("contributor"), name="../../evil.txt").status_code == 201
    tenant, doc = fakes[0]
    assert (tenant, doc["filename"]) == (ACME, "evil.txt")
    assert (tmp_path / ACME / doc["id"]).read_bytes() == b"Leave is 24 days."


@pytest.mark.parametrize("headers,access", [
    (roles("employee"), "employee"), (roles("contributor"), "hr_admin")])
def test_upload_denied(fakes, headers, access):
    assert upload(headers, access=access).status_code == 403
    assert not fakes


def test_upload_needs_sign_in():
    assert upload({}).status_code == 401


def empty_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("other.txt", "x")
    return buffer.getvalue()


@pytest.mark.parametrize("name,data", [
    ("a.exe", b"MZ"), ("a.pdf", b"not a pdf"), ("a.docx", empty_zip()),
    ("a.txt", b"\x00\x01"), ("a.txt", b"")])
def test_bad_files_rejected(fakes, name, data):
    assert upload(roles("contributor"), name=name, data=data).status_code == 422
    assert not fakes


def test_too_large(monkeypatch, fakes):
    monkeypatch.setattr(main.settings, "max_upload_bytes", 10)
    assert upload(roles("contributor"), data=b"x" * 11).status_code == 413


def test_failed_insert_leaves_no_file(monkeypatch, tmp_path):
    async def broken(*args):
        raise OSError("x")

    monkeypatch.setattr(main.db, "insert_document", broken)
    assert upload(roles("contributor")).status_code == 503
    assert not list((tmp_path / ACME).iterdir())


def test_forbidden_looks_like_missing():
    reply = client.get("/api/v1/documents/" + ACME, headers=roles("employee"))
    assert reply.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_media_types():
    assert documents.media_type("a.pdf", b"%PDF-1.7") == "application/pdf"
    assert documents.media_type("a.md", b"# hi") == "text/markdown"

import pytest

from app import main
from test_api import ACME, KEY, client, token


@pytest.fixture
def calls(monkeypatch, tmp_path):
    seen = {"result": "deleted", "vectors": [], "db": []}

    async def delete(url, tenant, actor, request_id, roles, document_id):
        seen["db"].append(tenant)
        return seen["result"]

    monkeypatch.setattr(main, "signing_key", lambda t: KEY.public_key())
    monkeypatch.setattr(main.db, "delete_document", delete)
    monkeypatch.setattr(main.vectors, "replace_document", lambda i, p: seen["vectors"].append((i, p)))
    monkeypatch.setattr(main.settings, "file_root", str(tmp_path))
    return seen


def delete(*roles):
    return client.delete(f"/api/v1/documents/{ACME}",
                         headers=token(realm_access={"roles": list(roles)}))


def test_delete_removes_vectors(calls):
    assert delete("contributor").status_code == 200
    assert calls["db"] == [ACME] and calls["vectors"] == [(ACME, [])]


def test_employee_cannot_delete(calls):
    assert delete("employee").status_code == 403
    assert not calls["db"]


@pytest.mark.parametrize("result,status", [("missing", 404), ("busy", 409)])
def test_nothing_is_cleaned_when_not_deleted(calls, result, status):
    calls["result"] = result
    assert delete("contributor").status_code == status
    assert not calls["vectors"]

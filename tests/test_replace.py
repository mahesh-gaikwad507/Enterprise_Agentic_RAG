import pytest

from app import main
from test_api import ACME, KEY, client, token


@pytest.fixture
def state(monkeypatch, tmp_path):
    data = {"old": {"id": ACME, "status": "READY", "allowed_roles": ["hr_admin"]}, "saved": []}

    async def visible(url, tenant, roles, document_id=None):
        return [data["old"]] if data["old"] else []

    async def insert(url, tenant, actor, request_id, doc):
        data["saved"].append(doc)

    monkeypatch.setattr(main, "signing_key", lambda t: KEY.public_key())
    monkeypatch.setattr(main.db, "visible_documents", visible)
    monkeypatch.setattr(main.db, "insert_document", insert)
    monkeypatch.setattr(main.settings, "file_root", str(tmp_path))
    return data


def put(*roles, **form):
    return client.put(f"/api/v1/documents/{ACME}", files={"file": ("a.txt", b"v2")}, data=form,
                      headers=token(realm_access={"roles": list(roles)}))


def test_replacement_keeps_access_and_points_at_old(state):
    assert put("hr_admin").status_code == 202
    assert state["saved"][0]["allowed_roles"] == ["hr_admin"]
    assert state["saved"][0]["replaces_id"] == ACME


def test_replacement_cannot_change_access(state):
    assert put("hr_admin", access="employee").status_code == 422
    assert not state["saved"]


@pytest.mark.parametrize("roles,old,status", [
    (["employee"], True, 403), (["contributor"], True, 403), (["hr_admin"], False, 404)])
def test_replacement_denied(state, roles, old, status):
    if not old:
        state["old"] = None
    assert put(*roles).status_code == status
    assert not state["saved"]


def test_only_ready_documents_are_replaced(state):
    state["old"]["status"] = "UPLOADED"
    assert put("hr_admin").status_code == 409

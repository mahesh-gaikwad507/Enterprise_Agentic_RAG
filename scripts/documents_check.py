"""Document permission checks against the running stack. Adds two small synthetic files per run."""
import os
import sys
import time
import uuid

import httpx

API = "http://localhost:8000/api/v1"
TOKEN_URL = "http://keycloak:8080/realms/rag/protocol/openid-connect/token"
client = httpx.Client(timeout=30)
failed = False


def check(name, ok):
    global failed
    failed = failed or not ok
    print(("PASS " if ok else "FAIL ") + name)


def sign_in(user):
    reply = client.post(TOKEN_URL, data={
        "grant_type": "password", "client_id": "rag-cli",
        "username": user, "password": os.environ["DEMO_USER_PASSWORD"]})
    reply.raise_for_status()
    return {"Authorization": "Bearer " + reply.json()["access_token"]}


def upload(auth, access, text):
    return client.post(f"{API}/documents", headers=auth, data={"access": access},
                       files={"file": (f"{access}.txt", text.encode())})


def ids(auth):
    return {d["id"] for d in client.get(f"{API}/documents", headers=auth).json()["documents"]}


def wait_until_ready():
    for _ in range(80):
        try:
            if client.get("http://localhost:8000/health/ready").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(3)
    sys.exit("FAIL stack is not ready. Run: docker compose ps -a")


wait_until_ready()
hari, alice, gina = sign_in("hari"), sign_in("alice"), sign_in("gina")
run = uuid.uuid4().hex
public = upload(hari, "employee", f"Synthetic leave policy {run}")
secret = upload(hari, "hr_admin", f"Synthetic salary bands {run}")
check("HR admin can upload", public.status_code == 201 and secret.status_code == 201)
if failed:
    sys.exit(1)
public_id, secret_id = public.json()["id"], secret.json()["id"]

check("duplicate is refused", upload(hari, "employee", f"Synthetic leave policy {run}").status_code == 409)
check("employee cannot upload", upload(alice, "employee", "x " + run).status_code == 403)
check("employee sees the general document", public_id in ids(alice))
check("employee does not see the HR document", secret_id not in ids(alice))
check("employee cannot open the HR document",
      client.get(f"{API}/documents/{secret_id}", headers=alice).status_code == 404)
check("HR admin sees both", {public_id, secret_id} <= ids(hari))


def status(document_id):
    return client.get(f"{API}/documents/{document_id}", headers=hari).json()["status"]


for _ in range(60):
    if status(public_id) == status(secret_id) == "READY":
        break
    time.sleep(2)
check("worker indexes both documents", status(public_id) == status(secret_id) == "READY")
check("other tenant sees neither", not {public_id, secret_id} & ids(gina))
check("other tenant cannot open one",
      client.get(f"{API}/documents/{public_id}", headers=gina).status_code == 404)
def remove(auth, document_id):
    return client.delete(f"{API}/documents/{document_id}", headers=auth).status_code


check("employee cannot delete", remove(alice, public_id) == 403)
check("HR admin can delete", remove(hari, public_id) == 200)
check("deleted document is gone",
      client.get(f"{API}/documents/{public_id}", headers=alice).status_code == 404)
check("same file can be uploaded again",
      upload(hari, "employee", f"Synthetic leave policy {run}").status_code == 201)
def replace(auth, document_id, text):
    return client.put(f"{API}/documents/{document_id}", headers=auth,
                      files={"file": ("new.txt", text.encode())})


check("employee cannot replace", replace(alice, secret_id, "x " + run).status_code == 403)
newer = replace(hari, secret_id, f"Synthetic salary bands, version 2 {run}")
check("HR admin can replace", newer.status_code == 202)
new_id = newer.json().get("id", secret_id)
for _ in range(30):
    if status(new_id) == "READY":
        break
    time.sleep(2)
check("old version is retired once the new one is ready", new_id != secret_id
      and client.get(f"{API}/documents/{secret_id}", headers=hari).status_code == 404)
check("replacement keeps the HR-only access", new_id in ids(hari) and new_id not in ids(alice))
sys.exit(1 if failed else 0)

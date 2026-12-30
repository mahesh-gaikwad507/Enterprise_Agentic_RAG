"""Permission-filtered search against the running stack. Adds two synthetic files per run."""
import os
import sys
import time
import uuid

import httpx

API = "http://localhost:8000/api/v1"
TOKEN_URL = "http://keycloak:8080/realms/rag/protocol/openid-connect/token"
client = httpx.Client(timeout=60)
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
    reply = client.post(f"{API}/documents", headers=auth, data={"access": access},
                        files={"file": (f"{access}.txt", text.encode())})
    reply.raise_for_status()
    return reply.json()["id"]


def search(auth, question):
    reply = client.post(f"{API}/search", headers=auth, json={"question": question})
    reply.raise_for_status()
    return {r["document_id"] for r in reply.json()["results"]}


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
run = "zz" + uuid.uuid4().hex
public = upload(hari, "employee", f"Holiday rules {run}: staff receive 24 days of annual leave.")
secret = upload(hari, "hr_admin", f"Pay bands {run}: grade L3 earns 10 to 14 units.")
for _ in range(60):
    states = {client.get(f"{API}/documents/{i}", headers=hari).json()["status"]
              for i in (public, secret)}
    if states == {"READY"}:
        break
    time.sleep(2)
check("both documents are indexed", states == {"READY"})

# The run marker makes keyword search rank this run's files first.
check("employee finds the general document", public in search(alice, run))
check("employee never gets the HR document", secret not in search(alice, f"{run} pay bands grade L3"))
check("HR admin finds the HR document", secret in search(hari, f"{run} pay bands"))
check("other tenant gets neither", not {public, secret} & search(gina, f"{run} annual leave pay"))
sys.exit(1 if failed else 0)

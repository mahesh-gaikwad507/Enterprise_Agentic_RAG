"""Cited answers and abstention on the running stack. --provider-down expects no real model."""
import os
import sys
import time
import uuid

import httpx

API = "http://localhost:8000/api/v1"
TOKEN_URL = "http://keycloak:8080/realms/rag/protocol/openid-connect/token"
client = httpx.Client(timeout=90)
provider_down = "--provider-down" in sys.argv
failed = False


def check(name, ok, detail=""):
    global failed
    failed = failed or not ok
    print(("PASS " if ok else "FAIL ") + name, "" if ok else detail[:300])


def wait_until_ready():
    for _ in range(80):
        try:
            if client.get("http://localhost:8000/health/ready").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(3)
    sys.exit("FAIL stack is not ready. Run: docker compose ps -a")


def sign_in(user):
    reply = client.post(TOKEN_URL, data={
        "grant_type": "password", "client_id": "rag-cli",
        "username": user, "password": os.environ["DEMO_USER_PASSWORD"]})
    reply.raise_for_status()
    return {"Authorization": "Bearer " + reply.json()["access_token"]}


def ask(auth, question):
    return client.post(f"{API}/chat", headers=auth, json={"question": question})


wait_until_ready()
hari, alice, gina = sign_in("hari"), sign_in("alice"), sign_in("gina")
run = uuid.uuid4().hex[:8]
ids = []
for access, text in (
        ("employee", f"Leave policy {run}. Employees receive 24 days of annual leave each year."),
        ("hr_admin", f"Salary bands {run}. Pay grade L3 earns between 10 and 14 units.")):
    reply = client.post(f"{API}/documents", headers=hari, data={"access": access},
                        files={"file": (f"{access}-{run}.txt", text.encode())})
    reply.raise_for_status()
    ids.append(reply.json()["id"])
for _ in range(60):
    if all(client.get(f"{API}/documents/{i}", headers=hari).json()["status"] == "READY" for i in ids):
        break
    time.sleep(2)

reply = ask(alice, "How many days of annual leave do employees receive each year?")
if provider_down:
    check("model outage is safe", reply.status_code == 503
          and reply.json()["error"]["code"] == "MODEL_PROVIDER_UNAVAILABLE", reply.text)
else:
    body = reply.json()
    check("employee gets a cited answer", reply.status_code == 200 and body["status"] == "completed"
          and "24" in body["answer"] and bool(body["citations"]), reply.text)

secret = ask(alice, "What does pay grade L3 earn?")
check("employee learns nothing from the HR document",
      "14 units" not in secret.text and "hr_admin-" not in secret.text, secret.text)
for name, auth, question in (
        ("other tenant gets no answer", gina, f"Leave policy {run}: how many days of annual leave?"),
        ("unrelated question is not answered", alice, "What is the capital of Mars?")):
    reply = ask(auth, question)
    check(name, reply.status_code == 200 and reply.json()["status"] == "abstained", reply.text)
sys.exit(1 if failed else 0)

"""Smoke test, run inside the api container."""
import os
import sys
import time

import httpx

API = "http://localhost:8000"
TOKEN_URL = "http://keycloak:8080/realms/rag/protocol/openid-connect/token"
client = httpx.Client(timeout=40)


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, "" if ok else detail)
    if not ok:
        sys.exit(1)


for _ in range(60):
    try:
        ready = client.get(f"{API}/health/ready")
        if ready.status_code == 200:
            break
    except httpx.HTTPError:
        ready = None
    time.sleep(3)
check("stack ready", ready is not None and ready.status_code == 200, ready and ready.text)

check("no token is rejected",
      client.post(f"{API}/api/v1/chat", json={"question": "hi"}).status_code == 401)

for user, tenant in (("alice", "11111111-1111-4111-8111-111111111111"),
                     ("gina", "22222222-2222-4222-8222-222222222222")):
    reply = client.post(TOKEN_URL, data={
        "grant_type": "password", "client_id": "rag-cli",
        "username": user, "password": os.environ["DEMO_USER_PASSWORD"]})
    check(f"{user} signs in", reply.status_code == 200, reply.text)
    auth = {"Authorization": "Bearer " + reply.json()["access_token"]}
    me = client.get(f"{API}/api/v1/me", headers=auth)
    check(f"{user} belongs to {tenant}",
          me.status_code == 200 and me.json()["tenant_id"] == tenant, me.text)

chat = client.post(f"{API}/api/v1/chat", json={"question": "What is the capital of Mars?"},
                   headers=auth)
check("question without evidence is not answered",
      chat.status_code == 200 and chat.json()["status"] == "abstained", chat.text)

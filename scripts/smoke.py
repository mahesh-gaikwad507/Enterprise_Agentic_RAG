"""Smoke test, run inside the api container. --provider-down expects a safe 503 from chat."""
import os
import sys
import time

import httpx

API = "http://localhost:8000"
TOKEN_URL = "http://keycloak:8080/realms/rag/protocol/openid-connect/token"
provider_down = "--provider-down" in sys.argv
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

chat = client.post(f"{API}/api/v1/chat", json={"question": "Say hello."}, headers=auth)
if provider_down:
    check("provider failure is safe", chat.status_code == 503
          and chat.json()["error"]["code"] == "MODEL_PROVIDER_UNAVAILABLE", chat.text)
else:
    check("chat passes through the gateway", chat.status_code == 200, chat.text)

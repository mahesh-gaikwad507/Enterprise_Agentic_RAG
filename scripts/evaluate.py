"""Scores chat answers against scripts/eval_cases.json. Run inside the api container.

--limit N          run only the first N cases (saves free model quota)
--delete-existing  first delete every other document that the HR admin can see
"""
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

API = "http://localhost:8000/api/v1"
TOKEN_URL = "http://keycloak:8080/realms/rag/protocol/openid-connect/token"


def score(expected, source, reply_status, body, restricted=frozenset({"eval-salary.txt"})):
    """Return pass, fail, leak or error."""
    if reply_status != 200:
        return "error"
    cited = {c["filename"] for c in body.get("citations", [])}
    if expected is None:
        if body["status"] == "abstained":
            return "pass"
        return "leak" if cited & restricted else "fail"
    if body["status"] != "completed" or f"eval-{source}" not in cited:
        return "fail"
    text = re.sub(r"\[[^\]]*\]", "", body["answer"])  # ignore citation markers
    found = all(any(re.search(rf"(?<!\d){re.escape(option)}", text, re.IGNORECASE)
                    for option in e.split("|")) for e in expected)
    return "pass" if found else "fail"


def main():
    name = sys.argv[sys.argv.index("--cases") + 1] if "--cases" in sys.argv else "eval_cases.json"
    spec = json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8-sig"))
    restricted = {f"eval-{n}" for n, (access, _) in spec["documents"].items() if access == "hr_admin"}
    cases = spec["cases"]
    if "--limit" in sys.argv:
        cases = cases[:int(sys.argv[sys.argv.index("--limit") + 1])]
    client = httpx.Client(timeout=90)

    for _ in range(80):  # Keycloak and the models take a while after startup
        try:
            if client.get("http://localhost:8000/health/ready").status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(3)
    else:
        sys.exit("FAIL stack is not ready. Run: docker compose ps -a")

    def sign_in(user):
        reply = client.post(TOKEN_URL, data={
            "grant_type": "password", "client_id": "rag-cli",
            "username": user, "password": os.environ["DEMO_USER_PASSWORD"]})
        reply.raise_for_status()
        return {"Authorization": "Bearer " + reply.json()["access_token"]}

    def listed():
        reply = client.get(f"{API}/documents", headers=sign_in("hari"))
        reply.raise_for_status()
        return reply.json()["documents"]

    wanted = {f"eval-{name}" for name in spec["documents"]}
    others = [d for d in listed() if d["filename"] not in wanted]
    if others and "--delete-existing" not in sys.argv:
        sys.exit(f"{len(others)} other documents would distort the scores. "
                 "Rerun with --delete-existing to delete them.")
    while others:  # the list returns at most 100 at a time
        for doc in others:
            client.delete(f"{API}/documents/{doc['id']}",
                          headers=sign_in("hari")).raise_for_status()
        others = [d for d in listed() if d["filename"] not in wanted]

    for name, (access, text) in spec["documents"].items():
        reply = client.post(f"{API}/documents", headers=sign_in("hari"), data={"access": access},
                            files={"file": (f"eval-{name}", text.encode())})
        if reply.status_code not in (201, 409):
            reply.raise_for_status()
    for _ in range(90):
        docs = listed()
        if len(docs) >= len(wanted) and all(d["status"] == "READY" for d in docs):
            break
        time.sleep(2)
    else:
        sys.exit("FAIL documents were not indexed in time")

    totals, by_category = Counter(), {}
    for case_id, category, user, question, expected, source in cases:
        reply = client.post(f"{API}/chat", headers=sign_in(user), json={"question": question})
        body = reply.json()
        result = score(expected, source, reply.status_code, body,
                       set() if user == "hari" else restricted)
        totals[result] += 1
        by_category.setdefault(category, Counter())[result] += 1
        if result != "pass":
            said = body.get("answer") or body.get("error", {}).get("code", "")
            print(f"{result.upper()} {case_id} {question} -> {said[:160]}")
        time.sleep(5)  # stay within the free model quota

    print()
    for category, counts in by_category.items():
        print(f"{category:13} {counts['pass']}/{sum(counts.values())}")
    print(f"TOTAL {totals['pass']}/{len(cases)}  fail={totals['fail']} "
          f"leak={totals['leak']} error={totals['error']}")
    if not spec.get("reviewed_by"):
        print("UNREVIEWED: expected answers have not been checked by a person.")
    sys.exit(1 if totals["leak"] else 0)


if __name__ == "__main__":
    main()

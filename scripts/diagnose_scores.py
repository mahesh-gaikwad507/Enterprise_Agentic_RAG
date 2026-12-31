"""Prints the reranker's best score for each evaluation question. No model calls are made."""
import json
from pathlib import Path

from app import answering

spec = json.loads(Path("/scripts/eval_cases.json").read_text(encoding="utf-8-sig"))
for case_id, category, user, question, expected, source in spec["cases"]:
    if user == "gina":
        continue
    names = [n for n, (access, _) in spec["documents"].items()
             if user == "hari" or access == "employee"]
    scored = sorted(zip(answering.scores(question, [spec["documents"][n][1] for n in names]), names),
                    reverse=True)
    score, best = scored[0]
    wanted = next((f"{s:6.2f}" for s, n in scored if n == source), "     -")
    print(f"{case_id} {'ANSWER ' if expected else 'ABSTAIN'} best={score:6.2f} {best:14} source={wanted}")

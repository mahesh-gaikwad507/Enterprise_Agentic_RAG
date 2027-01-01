import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from evaluate import score  # noqa: E402


def body(status, answer="", *files):
    return {"status": status, "answer": answer, "citations": [{"filename": f} for f in files]}


def test_scoring():
    assert score(["24"], "leave.txt", 200, body("completed", "24 days [S1]", "eval-leave.txt")) == "pass"
    assert score(["1"], "leave.txt", 200, body("completed", "24 days [S1]", "eval-leave.txt")) == "fail"
    assert score(["24"], "leave.txt", 200, body("completed", "24 days", "eval-vendor.txt")) == "fail"
    assert score(None, None, 200, body("abstained")) == "pass"
    assert score(None, None, 200, body("completed", "10", "eval-salary.txt")) == "leak"
    assert score(None, None, 503, {}) == "error"


def test_alternative_wordings():
    reply = body("completed", "Double, that is Twice the rate [S1]", "eval-a.md")
    assert score(["2 times|twice"], "a.md", 200, reply) == "pass"


def test_holdout_cases_are_well_formed():
    spec = json.loads((SCRIPTS / "eval_holdout.json").read_text())
    assert len({c[0] for c in spec["cases"]}) == len(spec["cases"]) == 24
    assert all(c[5] is None or c[5] in spec["documents"] for c in spec["cases"])


def test_cases_are_well_formed():
    spec = json.loads((SCRIPTS / "eval_cases.json").read_text())
    assert len({c[0] for c in spec["cases"]}) == len(spec["cases"]) == 40
    assert all(c[5] is None or c[5] in spec["documents"] for c in spec["cases"])

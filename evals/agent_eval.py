"""End-to-end check of the deployed agent: right answer, right file cited, and "I don't know"
when the documents can't answer.

    python -m evals.agent_eval                       uses the live Space
    AGENT_URL=http://localhost:7860 python -m evals.agent_eval

Sends 20 questions to POST {AGENT_URL}/ask (15 answerable from evals/questions.json, 5
unanswerable). The live Space allows 40 questions a day, so this uses half of a day's
quota. Results are saved to evals/agent_results.md.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_URL = os.getenv("AGENT_URL", "https://anjalik11-mcp-agent-api.hf.space").rstrip("/")
OUT = ROOT / "evals" / "agent_results.md"

# question id -> the fact the answer must contain (any one of the options; digits compared
# without commas, any kind of space accepted)
EXPECTED = {
    1: "5", 4: "11:00", 6: "60 days", 13: "14", 16: "5 minutes", 22: "180", 23: "12",
    30: "6,000", 31: "1,999", 32: "14", 36: "100", 38: "21:00", 40: "9,800", 41: ("6", "six"), 44: "50,000",
}
REFUSAL = re.compile(
    r"(don't|do not|does not|doesn't|didn't|did not|isn't|is not|no information|not (?:in|covered|mentioned|"
    r"specified|available|found|included|contain)|couldn't find|could not find|unable to find|no relevant)",
    re.IGNORECASE,
)


def ask(question: str) -> dict:
    req = urllib.request.Request(f"{AGENT_URL}/ask", data=json.dumps({"question": question}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read())


def _options(expected: str | tuple[str, ...]) -> tuple[str, ...]:
    return expected if isinstance(expected, tuple) else (expected,)


def normalise(text: str) -> str:
    # split() also breaks on non-breaking spaces, which models often put in "60\u202fdays"
    return " ".join(text.split()).replace(",", "").lower()


def check_answerable(q: dict, result: dict) -> dict:
    answer = result.get("answer", "")
    sources = {r["source"] for r in q["relevant"]}
    return {
        "correct": any(normalise(e) in normalise(answer) for e in _options(EXPECTED[q["id"]])),
        "cited": any(s in answer for s in sources),
        "searched": any(step.get("tool") == "search_docs" for step in result.get("steps", [])),
    }


def check_unanswerable(result: dict) -> dict:
    answer = result.get("answer", "")
    return {"declined": bool(REFUSAL.search(answer)), "searched": any(
        step.get("tool") == "search_docs" for step in result.get("steps", []))}


def main() -> None:
    questions = {q["id"]: q for q in json.loads((ROOT / "evals" / "questions.json").read_text(encoding="utf-8"))}
    answerable = [questions[i] for i in EXPECTED]
    unanswerable = [q for q in questions.values() if not q["relevant"]]
    lines = [f"# Agent end-to-end check ({AGENT_URL})\n", "| # | Question | Result | Answer (start) |", "|---|---|---|---|"]
    passed = cited = declined = 0
    for q in answerable + unanswerable:
        try:
            result = ask(q["question"])
        except Exception as exc:  # report and keep going
            result = {"answer": f"ERROR: {exc}"}
        if q["relevant"]:
            c = check_answerable(q, result)
            passed += c["correct"]
            cited += c["correct"] and c["cited"]
            verdict = ("correct" if c["correct"] else "WRONG") + (", cited" if c["cited"] else ", no citation")
        else:
            c = check_unanswerable(result)
            declined += c["declined"]
            verdict = "said it doesn't know" if c["declined"] else "ANSWERED ANYWAY"
        snippet = " ".join(result.get("answer", "").split())[:90].replace("|", "/")
        lines.append(f"| {q['id']} | {q['question']} | {verdict} | {snippet} |")
        print(lines[-1], flush=True)
        time.sleep(3)
    lines.insert(1, f"**Answerable:** {passed}/{len(answerable)} correct, {cited}/{len(answerable)} correct with the "
                    f"right file cited. **Unanswerable:** {declined}/{len(unanswerable)} declined instead of guessing.\n")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + lines[1])


if __name__ == "__main__":
    main()

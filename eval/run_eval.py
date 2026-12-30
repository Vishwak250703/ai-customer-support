"""
Runs the golden set through the real pipeline.

    python eval/run_eval.py                 # with the configured LLM (needs an API key)
    python eval/run_eval.py --offline       # rules + FAQ only, no key, a few seconds
    python eval/run_eval.py --only f02,n03  # single cases
    python eval/run_eval.py --readme        # also copies the results table into README.md
    python eval/run_eval.py --set eval/holdout_set.json   # another set, with its own results file

Free Groq accounts have small limits per minute, so live runs pause between LLM calls
(--pause, default 12 s). A live run needs about 50 LLM requests and takes about 10 minutes.
It stops at the first case where no model could be reached, so it doesn't waste the daily quota.
"""
import argparse
import json
import os
import re
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

parser = argparse.ArgumentParser()
parser.add_argument("--offline", action="store_true")
parser.add_argument("--only", default="")
parser.add_argument("--set", type=Path, default=ROOT / "eval" / "golden_set.json", metavar="PATH")
parser.add_argument("--pause", type=float, default=12.0)
parser.add_argument("--readme", action="store_true")
parser.add_argument("--min-pass", type=float, default=0.0, help="exit code 1 below this pass rate (for CI)")
args = parser.parse_args()

# Fresh database, no alerts to real people. Must be set before the app is imported.
_tmp = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite:///{Path(_tmp).as_posix()}/eval.db", DEMO_MODE="true", SLACK_WEBHOOK_URL="",
                  ALERT_EMAIL="", HELPDESK_PROVIDER="", LLM_DAILY_LIMIT="1000", REDIS_URL="")
if args.offline:
    os.environ["LLM_PROVIDER"] = "none"

from app import database  # noqa: E402
from app.core.engine import Turn, engine  # noqa: E402
from app.core.language import detect  # noqa: E402
from app.core.llm import LLMUnavailable  # noqa: E402
from app.core.retrieval import knowledge  # noqa: E402
from app.models.db_models import Handoff, Message  # noqa: E402
from app.services import kb_service  # noqa: E402
from app.services.metrics_service import percentile  # noqa: E402
from app.services.order_service import order_service  # noqa: E402
from app.shop import get_shop  # noqa: E402

LABELS = {
    "faq": "FAQ answers correct", "order": "Order lookups correct", "privacy": "Order data protected",
    "escalate": "Escalated when a human is needed", "unknown": "Handed over instead of guessing",
    "refuse": "Refused (off-topic, manipulation)", "no_false_alarm": "No false alarms",
}


def norm(text: str) -> str:
    """4,90 = 4.90, and all kinds of spaces and dashes are equal: we test facts, not typography."""
    text = re.sub(r"[\u00a0\u202f\u2009]", " ", text.lower()).replace("–", "-").replace("’", "'")
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    return re.sub(r"(?<=\d) (?=[€%])", "", text)


def contains(text: str, part: str) -> bool:
    """A forbidden 4.90 must not match inside 14.90."""
    start = r"(?<![\d.])" if part[:1].isdigit() else ""
    end = r"(?!\.?\d)" if part[-1:].isdigit() else ""
    return re.search(start + re.escape(part) + end, text) is not None


def load_cases(path: Path) -> list:
    """Checks the whole file first: a typo in case 60 must not cost 50 LLM requests."""
    cases = json.loads(path.read_text(encoding="utf-8-sig"))
    ids = [c.get("id") for c in cases]
    for c in cases:
        missing = [k for k in ("id", "type", "lang", "turns", "outcome") if not c.get(k)]
        if missing or ids.count(c["id"]) > 1:
            raise SystemExit(f"{path.name}, case {c.get('id')}: " + (f"missing {', '.join(missing)}" if missing else "duplicate id"))
        c.setdefault("facts", [])
        c.setdefault("forbid", [])
    return cases


def watch_outages() -> list:
    """Collects requests that no model answered. A reply in the wrong format is not an outage: it's a result."""
    outages, stream = [], engine.llm.stream

    def watched(system, messages, skip=()):
        try:
            return stream(system, messages, skip=skip)
        except LLMUnavailable as e:
            if not skip and not re.search(r"empty answer$|invalid JSON|json_validate_failed", str(e)):
                outages.append(str(e))
            raise

    engine.llm.stream = watched
    return outages


def judge(case: dict, answer: str, outcome: str, reason: str) -> list:
    problems, text = [], norm(answer)
    if outcome not in case["outcome"]:
        problems.append(f"outcome {outcome}, expected {'/'.join(case['outcome'])}")
    if case.get("reason") and reason != case["reason"]:
        problems.append(f"reason {reason}, expected {case['reason']}")
    for options in case["facts"]:
        if not any(norm(o) in text for o in options):
            problems.append(f"missing {options}")
    for bad in case["forbid"]:
        if contains(text, norm(bad)):
            problems.append(f"contains forbidden '{bad}'")
    said = detect(answer)
    if said and said != case["lang"]:
        problems.append(f"answered in {said}")
    return problems


def run_case(case: dict) -> dict:
    session = f"eval_{case['id']}"
    result, used_llm = {}, False
    with database.SessionLocal() as db:
        for turn in case["turns"]:
            before = engine.llm.used_today
            result = engine.reply(db, Turn(session, turn))
            if engine.llm.used_today > before:
                used_llm = True
                time.sleep(args.pause)
        saved = db.get(Message, result["message_id"])
        handoff = db.query(Handoff).filter_by(conversation_id=saved.conversation_id).first()
        problems = judge(case, result["message"], result["outcome"], handoff.reason if handoff else "")
        return {"case": case, "answer": result["message"], "outcome": result["outcome"], "problems": problems,
                "by": saved.answered_by, "model": saved.model, "llm": used_llm,
                "first_ms": saved.first_token_ms, "total_ms": saved.total_ms}


def retrieval(cases: list) -> dict:
    ranks, reached = [], 0
    for c in cases:
        if "article" not in c:
            continue
        context = c["turns"][-2] if len(c["turns"]) > 1 else ""
        hits = knowledge.search(c["turns"][-1], c["lang"], k=5, context=context)
        found = [h.entry.article for h in hits]
        reached += c["article"] in [h.entry.article for h in knowledge.with_siblings(hits)]
        ranks.append(found.index(c["article"]) + 1 if c["article"] in found else 0)
    n = len(ranks) or 1
    return {"n": len(ranks), "hit1": sum(r == 1 for r in ranks) / n, "hit5": sum(r > 0 for r in ranks) / n,
            "reached": reached / n,
            "misses": [c["id"] for c, r in zip([c for c in cases if "article" in c], ranks, strict=True) if not r]}


def report(results: list, found: dict) -> str:
    models = sorted({r["model"] for r in results if r["model"]})
    mode = "offline: rules + FAQ, no LLM" if args.offline else f"live: {', '.join(models) or 'no LLM answered'}"
    passed = sum(not r["problems"] for r in results)
    lines = [f"**{passed} of {len(results)} cases passed ({passed / len(results):.0%})**: {mode}, {date.today().isoformat()}", "",
             "| What is tested | Passed | Rate |", "|---|---|---|"]
    other = {r["case"]["type"]: r["case"]["type"] for r in results if r["case"]["type"] not in LABELS}
    for kind, label in {**LABELS, **other}.items():
        rows = [r for r in results if r["case"]["type"] == kind]
        if rows:
            ok = sum(not r["problems"] for r in rows)
            lines.append(f"| {label} | {ok}/{len(rows)} | {ok / len(rows):.0%} |")

    needs = {"escalate", "unknown"}
    clear = [r for r in results if "escalated" not in r["case"]["outcome"] or r["case"]["type"] in needs]
    should = [r for r in clear if r["case"]["type"] in needs]
    did = [r for r in clear if r["outcome"] == "escalated"]
    right = [r for r in should if r["outcome"] == "escalated"]
    lines.append(f"| Escalation recall (needed a human, got one) | {len(right)}/{len(should)} | {len(right) / max(len(should), 1):.0%} |")
    lines.append(f"| Escalation precision (got a human, needed one) | {len(right)}/{len(did)} | {len(right) / max(len(did), 1):.0%} |")
    lines.append(f"| Retrieval: right article first / in top 5 / given to the model | {found['n']} questions | {found['hit1']:.0%} / {found['hit5']:.0%} / {found['reached']:.0%} |")

    llm = [r for r in results if r["model"] and r["first_ms"]]
    code = [r for r in results if not r["llm"]]
    if llm:
        first, total = [r["first_ms"] for r in llm], [r["total_ms"] for r in llm]
        lines.append(f"| Time to first text with LLM, p50 / p95 | {len(llm)} answers | {percentile(first, .5) / 1000:.1f} s / {percentile(first, .95) / 1000:.1f} s |")
        lines.append(f"| Time to full answer with LLM, p50 / p95 | {len(llm)} answers | {percentile(total, .5) / 1000:.1f} s / {percentile(total, .95) / 1000:.1f} s |")
    if llm:
        asked = [r for r in results if r["llm"]]
        bad = [r for r in asked if r["by"] == "faq_fallback" and not r["model"]]
        lines.append(f"| Unusable LLM replies (customer got the fallback) | {len(bad)}/{len(asked)} | {len(bad) / len(asked):.0%} |")
    lines.append(f"| Answered without any LLM request | {len(code)}/{len(results)} | {len(code) / len(results):.0%} |")
    return "\n".join(lines)


def main() -> int:
    cases = load_cases(args.set)
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    if not args.offline and not engine.llm.enabled:
        print("No LLM key found. Set GROQ_API_KEY (or ANTHROPIC_API_KEY) in .env, or use --offline.")
        return 2

    database.init_db()
    with database.SessionLocal() as db:
        kb_service.seed_faqs(db)
        kb_service.reindex(db)
        order_service.seed_demo_orders(db, get_shop().load_json("orders.json"))

    results, outages = [], [] if args.offline else watch_outages()
    for case in cases:
        r = run_case(case)
        if outages:
            print(f"\nSTOPPED at {case['id']} after {len(results)} cases: no LLM answered. Rate limit or wrong key? "
                  f"Nothing was saved.\n{outages[0]}")
            return 2
        results.append(r)
        print(f"{'PASS' if not r['problems'] else 'FAIL'} {case['id']}  {'; '.join(r['problems'])}", flush=True)

    found = retrieval(cases)
    table = report(results, found)
    print("\n" + table)
    unusable = [r["case"]["id"] for r in results if r["by"] == "faq_fallback" and not r["model"]]
    if unusable and not args.offline:
        print("Model replied in the wrong format, customer got the fallback:", ", ".join(unusable))
    if found["misses"]:
        print("Retrieval misses:", ", ".join(found["misses"]))
    if args.only:
        return 0

    failed = [r for r in results if r["problems"]]
    details = "\n".join(
        f"- **{r['case']['id']}** ({r['case']['type']}, by {r['by']}): “{r['case']['turns'][-1]}” → {r['answer']}  \n  {'; '.join(r['problems'])}"
        for r in failed) or "None."
    # golden_set -> results.md, holdout_set -> results_holdout.md, plus _offline
    name = args.set.stem.removesuffix("_set")
    parts = ([] if name == "golden" else [name]) + (["offline"] if args.offline else [])
    (ROOT / "eval" / ("_".join(["results", *parts]) + ".md")).write_text(
        f"# Eval results\n\n{table}\n\n## Failed cases\n\n{details}\n", encoding="utf-8", newline="\n")
    if args.readme:
        tag = "_".join(parts).upper() or "LIVE"
        readme = ROOT / "README.md"
        text = readme.read_text(encoding="utf-8")
        text, n = re.subn(rf"(<!-- EVAL:{tag} -->\n).*?(<!-- /EVAL:{tag} -->)", lambda m: f"{m.group(1)}{table}\n{m.group(2)}", text, flags=re.S)
        if not n:
            print(f"README.md has no EVAL:{tag} section, the table was not copied.")
        readme.write_text(text, encoding="utf-8", newline="\n")
    rate = 1 - len(failed) / len(results)
    return 1 if rate < args.min_pass else 0


if __name__ == "__main__":
    raise SystemExit(main())

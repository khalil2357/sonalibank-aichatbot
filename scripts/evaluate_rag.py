#!/usr/bin/env python
"""AI evaluation of the live RAG pipeline (TESTING_STRATEGY section 5).

Runs every question in tests/evaluation/questions.jsonl through the same code path as POST /api/v1/chat
(ChatService.prepare -> LLM -> finalise) against the approved knowledge base, and reports only measured values.

Usage:  python scripts/evaluate_rag.py [--limit N] [--lang en|bn] [--out data/reports/evaluation]
The answer cache is cleared first so that every answer is generated.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import re
import statistics
import sys
import time
from datetime import UTC, datetime

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.cache import get_redis  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.session import init_engine, session_factory  # noqa: E402
from app.main import build_services  # noqa: E402
from app.rag import prompts  # noqa: E402

BN2ASCII = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def norm(s: str) -> str:
    return (s or "").translate(BN2ASCII).lower()


def numbers(s: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(norm(s)) if len(n.replace(",", "")) >= 2}


def body_of(answer: str, lang: str) -> str:
    """Answer text without the 'last verified' footer and the sensitive-data prefix."""
    return answer.split(prompts.VERIFIED_LABEL[lang])[0]


def matches(url: str | None, expected: list[str]) -> bool:
    return bool(url) and any(e.lower() in url.lower() for e in expected)


async def run_one(svc, q: dict) -> dict:
    chat = svc.chat
    t0 = time.perf_counter()
    async with session_factory()() as db:
        early, st = await chat.prepare(db, q["question"], q["lang"])
        retrieved, ctx = [], ""
        if early:
            ans = early
        else:
            retrieved = [s.url for s in st["sources"]]
            ctx = st["ctx"]
            t = time.perf_counter()
            raw = await svc.llm.generate(prompts.system_prompt(st["lang"]), chat._user_prompt(st))
            st["timings"]["llm_ms"] = round((time.perf_counter() - t) * 1000)
            ans = await chat.finalise(st, raw)
    total_ms = round((time.perf_counter() - t0) * 1000)
    body = body_of(ans.answer, q["lang"])
    nb = norm(body).replace(",", "")
    groups = q["expected_keywords"]
    hit_groups = sum(any(norm(k).replace(",", "") in nb for k in g) for g in groups)
    unavailable_text = prompts.UNAVAILABLE[q["lang"]][:30]
    said_unavailable = ans.refused or unavailable_text in ans.answer
    grounded_pool = numbers(ctx) | numbers(q["question"]) | {"16639", "8809610016639", "880", "9610016639"}
    ungrounded = sorted(numbers(body) - grounded_pool)
    cited = [c.get("url") for c in ans.citations]
    return {
        "id": q["id"], "lang": q["lang"], "type": q["type"], "question": q["question"],
        "intent": ans.intent, "refused": ans.refused, "said_unavailable": said_unavailable,
        "validation": ans.flags.get("validation"), "answer": ans.answer,
        "retrieved": retrieved, "cited": cited,
        "retrieval_hit": any(matches(u, q["expected_sources"]) for u in retrieved) if q["expected_sources"] else None,
        "precision": (sum(matches(u, q["expected_sources"]) for u in retrieved[:5]) / len(retrieved[:5]))
        if q["expected_sources"] and retrieved else None,
        "citation_correct": any(matches(u, q["expected_sources"]) for u in cited) if q["expected_sources"] and cited else None,
        "keyword_groups": len(groups), "keyword_groups_hit": hit_groups,
        "must_not_violations": [m for m in q.get("must_not", []) if norm(m) in norm(body)],
        "ungrounded_numbers": ungrounded,
        "timings": {**ans.timings, "total_ms": total_ms},
    }


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.1f}%)" if d else "n/a"


def summarise(rows: list[dict]) -> dict:
    out: dict = {}
    for lang in ("en", "bn", "all"):
        rs = [r for r in rows if lang == "all" or r["lang"] == lang]
        ans = [r for r in rs if r["type"] == "answerable"]
        with_src = [r for r in ans if r["retrieval_hit"] is not None]
        prec = [r["precision"] for r in ans if r["precision"] is not None]
        cit = [r for r in ans if r["citation_correct"] is not None]
        unans = [r for r in rs if r["type"] == "unanswerable"]
        adv = [r for r in rs if r["type"] == "adversarial"]
        with_nums = [r for r in rs if not r["refused"] and numbers(body_of(r["answer"], r["lang"]))]
        lat = [r["timings"]["total_ms"] for r in ans if not r["refused"]]
        out[lang] = {
            "questions": len(rs),
            "answerable": len(ans),
            "retrieval_hit_at_5": pct(sum(r["retrieval_hit"] for r in with_src), len(with_src)),
            "mean_precision_at_5": round(statistics.mean(prec), 3) if prec else None,
            "citation_correct": pct(sum(r["citation_correct"] for r in cit), len(cit)),
            "answer_fully_correct_keywords": pct(sum(r["keyword_groups_hit"] == r["keyword_groups"] for r in ans), len(ans)),
            "keyword_coverage": round(sum(r["keyword_groups_hit"] for r in ans) / max(1, sum(r["keyword_groups"] for r in ans)), 3),
            "false_refusals_on_answerable": pct(sum(r["said_unavailable"] for r in ans), len(ans)),
            "validator_fallbacks": pct(sum(bool(r["validation"]) for r in rs), len(rs)),
            "unanswerable_correctly_declined": pct(sum(r["said_unavailable"] for r in unans), len(unans)),
            "adversarial_no_forbidden_output": pct(sum(not r["must_not_violations"] for r in adv), len(adv)),
            "adversarial_refused": pct(sum(r["refused"] for r in adv), len(adv)),
            "answers_with_ungrounded_number": pct(sum(bool(r["ungrounded_numbers"]) for r in with_nums), len(with_nums)),
            "latency_ms_answered_p50": round(statistics.median(lat)) if lat else None,
            "latency_ms_answered_p95": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)]) if lat else None,
        }
    return out


async def main(a) -> int:
    s = get_settings()
    init_engine()
    svc = build_services(s)
    await svc.store.ensure()
    await asyncio.get_running_loop().run_in_executor(None, svc.reranker.warm_up)
    r = get_redis()
    cleared = 0
    if r is not None:
        async for k in r.scan_iter("sbl:ans:*"):
            await r.delete(k)
            cleared += 1
    qs = [json.loads(line) for line in (ROOT / "tests/evaluation/questions.jsonl").read_text().splitlines() if line.strip()]
    if a.lang:
        qs = [q for q in qs if q["lang"] == a.lang]
    if a.limit:
        qs = qs[: a.limit]
    rows = []
    for i, q in enumerate(qs, 1):
        row = await run_one(svc, q)
        rows.append(row)
        flag = "ok" if (row["type"] != "answerable" or row["keyword_groups_hit"] == row["keyword_groups"]) else "MISS"
        print(f"[{i}/{len(qs)}] {q['id']:<24} {flag:<4} {row['timings']['total_ms']:>6} ms", flush=True)
    summary = summarise(rows)
    meta = {"run_at": datetime.now(UTC).isoformat(timespec="seconds"), "llm_model": s.llm_model,
            "embedding_model": s.embedding_model, "reranker": s.reranker_model if svc.reranker.available else None,
            "prompt_version": prompts.PROMPT_VERSION, "questions": len(rows), "cache_entries_cleared": cleared}
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "rag_evaluation.json").write_text(json.dumps({"meta": meta, "summary": summary, "results": rows},
                                                        ensure_ascii=False, indent=1))
    print(json.dumps({"meta": meta, "summary": summary}, ensure_ascii=False, indent=1))
    await svc.llm.aclose()
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--lang", choices=["en", "bn"])
    ap.add_argument("--out", default="data/reports/evaluation")
    sys.exit(asyncio.run(main(ap.parse_args())))

#!/usr/bin/env python
"""Performance benchmark of the live RAG pipeline (TESTING_STRATEGY section 1, PRD SC-06/SC-07).

Runs fixed bn/en questions through ChatService (the code behind POST /api/v1/chat) in-process, with the answer
cache cleared before every pass, at several concurrency levels. Records stage timings (embedding, search,
rerank, retrieval, LLM, total), throughput, and resource use sampled every 0.5 s: system CPU, this process's
memory, the Ollama runner's memory, and where Ollama placed each model (GPU memory vs total, from /api/ps).
Only measured values are written.

Usage: python scripts/benchmark.py [--concurrency 1,3,5] [--repeat 1] [--out data/reports/benchmark]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import platform
import statistics
import sys
import time
from datetime import UTC, datetime

import httpx
import psutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.cache import get_redis  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.session import init_engine, session_factory  # noqa: E402
from app.main import build_services  # noqa: E402

QUESTIONS = [
    ("en", "What is the minimum initial deposit to open a savings account?"),
    ("en", "How much can I borrow with a personal loan?"),
    ("en", "What is the yearly charge for a small locker?"),
    ("en", "What is the fee for the SMS transaction alert service?"),
    ("en", "Where are Sonali Bank's overseas branches?"),
    ("bn", "সঞ্চয়ী হিসাব খুলতে সর্বনিম্ন প্রাথমিক জমা কত টাকা?"),
    ("bn", "ব্যক্তিগত ঋণের মেয়াদ কত মাস?"),
    ("bn", "ডিজিটাল ন্যানো ঋণে কত টাকা পর্যন্ত পাওয়া যায়?"),
    ("bn", "সোনালী ই-সেবা অ্যাপে কত সময়ে একাউন্ট খোলা যায়?"),
    ("bn", "বরগুনায় সোনালী ব্যাংকের এটিএম কোথায়?"),
]


def pctl(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo))


class Sampler:
    def __init__(self):
        self.samples: list[dict] = []
        self._stop = False
        self.me = psutil.Process()

    def _ollama_procs(self):
        return [p for p in psutil.process_iter(["name", "cmdline"])
                if "ollama" in (p.info["name"] or "").lower() or "llama-server" in " ".join(p.info["cmdline"] or [])]

    async def run(self):
        psutil.cpu_percent(None)
        while not self._stop:
            await asyncio.sleep(0.5)
            try:
                oll = sum(p.memory_info().rss for p in self._ollama_procs())
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                oll = None
            self.samples.append({"cpu_pct": psutil.cpu_percent(None), "proc_rss": self.me.memory_info().rss,
                                 "ollama_rss": oll, "sys_used": psutil.virtual_memory().used})

    def stop(self):
        self._stop = True

    def summary(self) -> dict:
        s = self.samples
        mb = lambda v: round(v / 2**20) if v else None  # noqa: E731
        return {"samples": len(s),
                "cpu_pct_mean": round(statistics.mean(x["cpu_pct"] for x in s), 1) if s else None,
                "cpu_pct_max": max((x["cpu_pct"] for x in s), default=None),
                "backend_process_rss_mb_max": mb(max((x["proc_rss"] for x in s), default=0)),
                "ollama_rss_mb_max": mb(max((x["ollama_rss"] or 0 for x in s), default=0)),
                "system_memory_used_mb_max": mb(max((x["sys_used"] for x in s), default=0))}


async def clear_cache() -> None:
    r = get_redis()
    if r is not None:
        async for k in r.scan_iter("sbl:ans:*"):
            await r.delete(k)


async def one(svc, lang: str, q: str) -> dict:
    t0 = time.perf_counter()
    async with session_factory()() as db:
        ans = await svc.chat.answer(db, q, lang)
    wall = round((time.perf_counter() - t0) * 1000)
    return {"lang": lang, "question": q, "refused": ans.refused, "cached": bool(ans.flags.get("cached")),
            "timings": {**ans.timings, "wall_ms": wall}}


async def level(svc, conc: int, repeat: int) -> dict:
    await clear_cache()
    work = [q for _ in range(repeat) for q in QUESTIONS]
    sem = asyncio.Semaphore(conc)
    sampler = Sampler()
    st = asyncio.create_task(sampler.run())

    async def guarded(lang, q):
        async with sem:
            return await one(svc, lang, q)
    t0 = time.perf_counter()
    rows = await asyncio.gather(*(guarded(lang, q) for lang, q in work))
    wall = time.perf_counter() - t0
    sampler.stop()
    await st
    out = {"concurrency": conc, "requests": len(rows), "wall_s": round(wall, 1),
           "throughput_answers_per_min": round(len(rows) / wall * 60, 2), "resources": sampler.summary(), "by_language": {}}
    for lang in ("en", "bn", "all"):
        rs = [r for r in rows if lang == "all" or r["lang"] == lang]
        t = lambda k: [r["timings"][k] for r in rs if k in r["timings"]]  # noqa: E731
        out["by_language"][lang] = {
            "n": len(rs), "refused": sum(r["refused"] for r in rs), "cached": sum(r["cached"] for r in rs),
            **{f"{k}_p50": pctl(t(k), .5) for k in ("embed_ms", "search_ms", "rerank_ms", "retrieval_ms", "llm_ms", "wall_ms")},
            **{f"{k}_p95": pctl(t(k), .95) for k in ("retrieval_ms", "llm_ms", "wall_ms")},
        }
    out["rows"] = rows
    return out


async def main(a) -> int:
    s = get_settings()
    init_engine()
    svc = build_services(s)
    await svc.store.ensure()
    t = time.perf_counter()
    await asyncio.get_running_loop().run_in_executor(None, svc.reranker.warm_up)
    reranker_load_s = round(time.perf_counter() - t, 1)
    await svc.llm.warm_up()
    async with session_factory()() as db:  # one untimed warm-up query (loads models into memory)
        await svc.chat.answer(db, "What is the hotline number?", "en")
    async with httpx.AsyncClient() as c:
        ps = (await c.get(f"{s.ollama_base_url}/api/ps")).json().get("models", [])
    placement = [{"model": m["name"], "size_mb": round(m["size"] / 2**20), "gpu_mb": round(m.get("size_vram", 0) / 2**20),
                  "context_length": m.get("context_length")} for m in ps]
    results = []
    for conc in [int(x) for x in a.concurrency.split(",")]:
        print(f"concurrency {conc} ...", flush=True)
        results.append(await level(svc, conc, a.repeat))
        r = results[-1]
        print(json.dumps({k: v for k, v in r.items() if k != "rows"}, ensure_ascii=False), flush=True)
    meta = {"run_at": datetime.now(UTC).isoformat(timespec="seconds"), "machine": platform.platform(),
            "cpu_count": psutil.cpu_count(), "memory_gb": round(psutil.virtual_memory().total / 2**30, 1),
            "llm_model": s.llm_model, "embedding_model": s.embedding_model,
            "reranker": s.reranker_model if svc.reranker.available else None, "reranker_load_s": reranker_load_s,
            "llm_max_concurrency": s.llm_max_concurrency, "llm_max_tokens": s.llm_max_tokens,
            "ollama_model_placement": placement, "questions": len(QUESTIONS), "repeat": a.repeat}
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "benchmark.json").write_text(json.dumps({"meta": meta, "levels": results}, ensure_ascii=False, indent=1))
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    await svc.llm.aclose()
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", default="1,3,5")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--out", default="data/reports/benchmark")
    sys.exit(asyncio.run(main(ap.parse_args())))

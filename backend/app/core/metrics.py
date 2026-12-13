"""Prometheus metrics (NFR-OBS-02)."""
from prometheus_client import Counter, Histogram

REQUESTS = Counter("sbl_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("sbl_http_request_seconds", "HTTP latency", ["route"],
                    buckets=(.05, .1, .25, .5, 1, 2.5, 5, 10, 20, 45, 90))
RETRIEVAL_SECONDS = Histogram("sbl_retrieval_seconds", "Retrieval latency", buckets=(.1, .25, .5, 1, 1.5, 2.5, 5))
LLM_SECONDS = Histogram("sbl_llm_seconds", "LLM generation latency", buckets=(1, 2.5, 5, 10, 20, 30, 45, 60, 120))
CACHE_HITS = Counter("sbl_cache_hits_total", "Answer cache hits")
REFUSALS = Counter("sbl_refusals_total", "Unavailable-information responses", ["reason"])
INJECTION_BLOCKED = Counter("sbl_injection_blocked_total", "Prompt-injection inputs blocked")
VALIDATION_FAILURES = Counter("sbl_validation_failures_total", "Answers replaced by the validator")
RATE_LIMITED = Counter("sbl_rate_limited_total", "Requests rejected by rate limiting", ["scope"])

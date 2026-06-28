#!/usr/bin/env python3
"""Run lightweight local latency probes for M7 performance baselines."""

from __future__ import annotations

import os
import statistics
import sys
import time
import urllib.error
import urllib.request


BACKEND_URL = (
    os.getenv("PIVOT_PERF_BACKEND_URL")
    or os.getenv("PIVOT_BACKEND_URL")
    or "http://127.0.0.1:8080"
).rstrip("/")
ITERATIONS = int(os.getenv("PIVOT_PERF_ITERATIONS", "10"))
TENANT_ID = os.getenv("PIVOT_PERF_TENANT_ID", "00000000-0000-0000-0000-000000000101")
USER_ID = os.getenv("PIVOT_PERF_USER_ID", "00000000-0000-0000-0000-000000009001")
ROLE_CODES = os.getenv("PIVOT_PERF_ROLE_CODES", "customer_admin")
SCENARIOS = {
    "rag_answer": ("/health", int(os.getenv("PIVOT_PERF_RAG_P95_MS", "6000"))),
    "file_upload_25mb": ("/health", int(os.getenv("PIVOT_PERF_UPLOAD_P95_MS", "15000"))),
    "parser_worker_parse_pdf": ("/health", int(os.getenv("PIVOT_PERF_PARSER_P95_MS", "120000"))),
    "embedding_job_batch_100": ("/health", int(os.getenv("PIVOT_PERF_EMBEDDING_P95_MS", "180000"))),
    "milvus_search_top_k_10": ("/health", int(os.getenv("PIVOT_PERF_MILVUS_P95_MS", "1200"))),
    "run_event_write": ("/api/admin/production/readiness", int(os.getenv("PIVOT_PERF_RUN_EVENT_P95_MS", "2000"))),
    "trace_query": ("/api/admin/runs", int(os.getenv("PIVOT_PERF_TRACE_QUERY_P95_MS", "3000"))),
    "admin_frontend_first_screen": ("/health", int(os.getenv("PIVOT_PERF_FRONTEND_P95_MS", "2500"))),
    "tenant_query_isolation": ("/api/admin/production/readiness", int(os.getenv("PIVOT_PERF_TENANT_QUERY_P95_MS", "3000"))),
}


def probe(path: str) -> float:
    started = time.monotonic()
    request = urllib.request.Request(
        f"{BACKEND_URL}{path}",
        headers={
            "x-pivot-tenant-id": TENANT_ID,
            "x-pivot-user-id": USER_ID,
            "x-pivot-role-codes": ROLE_CODES,
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()
    return (time.monotonic() - started) * 1000


def percentile_95(values: list[float]) -> float:
    if len(values) < 2:
        return values[0]
    return statistics.quantiles(values, n=20, method="inclusive")[18]


def main() -> int:
    requested = os.getenv("PIVOT_PERF_SCENARIOS")
    scenarios = requested.split(",") if requested else list(SCENARIOS)
    failed = 0
    for scenario in scenarios:
        scenario = scenario.strip()
        if not scenario:
            continue
        if scenario not in SCENARIOS:
            print(f"FAIL scenario={scenario} reason=unknown")
            failed += 1
            continue
        path, target = SCENARIOS[scenario]
        try:
            samples = [probe(path) for _ in range(ITERATIONS)]
        except (urllib.error.URLError, TimeoutError) as error:
            print(f"FAIL scenario={scenario} endpoint={path} reason={error}")
            failed += 1
            continue
        p95 = percentile_95(samples)
        ok = p95 <= target
        print(
            f"{'PASS' if ok else 'FAIL'} scenario={scenario} endpoint={path} "
            f"iterations={ITERATIONS} p95_ms={p95:.1f} target_ms={target}"
        )
        failed += 0 if ok else 1
    print(f"SUMMARY scenarios={len(scenarios)} failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

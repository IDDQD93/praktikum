"""Measure the local mentor HTTP API and export answers for manual review."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import yaml


def measure(question, url, concurrency):
    request = Request(url, data=json.dumps({"question": question["question"]}).encode(),
                      headers={"Content-Type": "application/json"})
    started = perf_counter()
    result = {}
    try:
        with urlopen(request, timeout=330) as response:
            status = response.status
            result = json.load(response)
    except HTTPError as error:
        status = error.code
    except (URLError, TimeoutError, ValueError):
        status = "network_or_protocol_error"
    return {
        "concurrency": concurrency, "id": question["id"], "type": question["type"],
        "question": question["question"], "reference": question.get("reference", ""),
        "expected_sources": json.dumps(question.get("gold", []), ensure_ascii=False),
        "status": status, "latency_ms": round((perf_counter() - started) * 1000),
        "refused": result.get("refused", ""), "answer": result.get("text", ""),
        "sources": json.dumps(result.get("sources", []), ensure_ascii=False),
        "grade": "", "review_note": "",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=Path("backend/mentor/eval/questions.yaml"))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--concurrency", nargs="+", type=int, default=[1, 2, 4])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    questions = yaml.safe_load(args.questions.read_text(encoding="utf-8"))
    if not questions or any(workers < 1 for workers in args.concurrency):
        parser.error("Provide questions and positive concurrency levels")
    url = f"http://127.0.0.1:{args.port}/api/mentor"
    warmup = measure(questions[0], url, 1)
    if warmup["status"] != 200:
        parser.error(f"Warm-up failed: {warmup['status']}")
    with args.output.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=warmup.keys())
        writer.writeheader()
        for workers in args.concurrency:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                rows = list(pool.map(lambda question: measure(question, url, workers), questions))
            writer.writerows(rows)
            stream.flush()
            timings = [row["latency_ms"] for row in rows if row["status"] == 200]
            summary = f"HTTP 200: {len(timings)}/{len(rows)}"
            if timings:
                summary += f", p50: {median(timings):.0f} ms"
            if len(timings) >= 2:
                summary += f", p95: {quantiles(timings, n=100, method='inclusive')[94]:.0f} ms"
            print(f"{workers} workers: {summary}", flush=True)


if __name__ == "__main__":
    main()

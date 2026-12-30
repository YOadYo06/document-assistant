"""Sends questions at a steady rate and reports p95 latency.

    python load/ask.py --rate 2 --seconds 60
The API must run with QUESTIONS_PER_MINUTE=100000, or the rate limit answers 429.
"""
import argparse
import io
import statistics
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
from reportlab.pdfgen import canvas


def prepare(client: httpx.Client) -> dict:
    res = client.post("/v1/auth/register",
                      json={"email": f"load-{uuid.uuid4().hex}@example.com", "password": "password123"})
    res.raise_for_status()
    headers = {"Authorization": f"Bearer {res.json()['token']}"}
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for page in range(1, 31):  # the "30-page PDF" of the requirements
        for line in range(30):
            pdf.drawString(50, 800 - line * 20, f"Rule {page}.{line}: team {page} books room {line} on request.")
        pdf.showPage()
    pdf.save()
    start = time.perf_counter()
    res = client.post("/v1/documents", headers=headers,
                      files={"file": ("load.pdf", buffer.getvalue(), "application/pdf")})
    res.raise_for_status()
    url = f"/v1/documents/{res.json()['id']}"
    while (status := client.get(url, headers=headers).json()["status"]) not in ("READY", "FAILED"):
        time.sleep(0.5)
    print(f"30-page ingestion: {time.perf_counter() - start:.1f} s ({status})")
    return headers


def ask(client: httpx.Client, headers: dict, number: int):
    conversation = client.post("/v1/conversations", headers=headers).json()["id"]
    start = time.perf_counter()
    first = None
    with client.stream("POST", f"/v1/conversations/{conversation}/messages", headers=headers,
                       json={"content": f"Which room does team {number % 30 + 1} book?"}) as res:
        res.raise_for_status()
        for line in res.iter_lines():
            if first is None and line == "event: token":
                first = time.perf_counter() - start
    return first, time.perf_counter() - start


def p95(values: list[float]) -> float:
    return statistics.quantiles(values, n=20)[-1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--rate", type=float, default=2, help="questions per second")
    parser.add_argument("--seconds", type=int, default=60)
    args = parser.parse_args()

    with httpx.Client(base_url=args.url, timeout=120) as client:
        headers = prepare(client)
        total = int(args.rate * args.seconds)
        with ThreadPoolExecutor(max_workers=200) as threads:
            begin = time.perf_counter()
            jobs = []
            for i in range(total):  # fixed arrival rate, even if the server slows down
                time.sleep(max(0, begin + i / args.rate - time.perf_counter()))
                jobs.append(threads.submit(ask, client, headers, i))
        results, errors = [], 0
        for job in jobs:
            try:
                results.append(job.result())
            except httpx.HTTPError:
                errors += 1
    first = [f for f, _ in results if f is not None]
    print(f"{total} questions, {errors} errors")
    print(f"first token p95: {p95(first):.2f} s   (target < 3 s)")
    print(f"full answer p95: {p95([t for _, t in results]):.2f} s   (target < 10 s)")
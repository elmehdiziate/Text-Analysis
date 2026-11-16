import csv
import glob
import os
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests


ANALYSER_URL = os.environ.get("ANALYSER_URL", "https://text-analyser-371557000335.europe-west2.run.app")
SAMPLE_DIR = os.environ.get("SAMPLE_DIR", "../sample_texts")
BATCH_SIZES = [1, 5, 10, 14]
REPEATS = 3
OUTPUT = "docs/benchmark_a3.csv"


def get_token():
    # Local analyser needs no token
    if ANALYSER_URL.startswith("http://localhost"):
        return None
    # gcloud.cmd on Windows, gcloud everywhere else
    gcloud = "gcloud.cmd" if sys.platform == "win32" else "gcloud"
    return subprocess.run([gcloud, "auth", "print-identity-token"],
                          capture_output=True, text=True, check=True).stdout.strip()


def send(path, token):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with open(path, "rb") as file:
        response = requests.post(ANALYSER_URL, files={"file": (os.path.basename(path), file.read())},
                                 headers=headers, timeout=120)
    response.raise_for_status()


def run_sequential(paths, token):
    start = time.perf_counter()
    for path in paths:
        send(path, token)
    return time.perf_counter() - start


def run_parallel(paths, token):
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(paths)) as pool:
        list(pool.map(lambda p: send(p, token), paths))
    return time.perf_counter() - start


def main():
    books = sorted(glob.glob(os.path.join(SAMPLE_DIR, "*.txt")))
    if not books:
        sys.exit(f"No .txt files found in {SAMPLE_DIR}")
    token = get_token()

    # Warm-up: one parallel batch so the timings below are not dominated by cold starts
    print("Warming up the analyser...")
    run_parallel(books, token)

    rows = []
    for size in BATCH_SIZES:
        paths = books[:size]
        for mode, runner in [("sequential", run_sequential), ("parallel", run_parallel)]:
            times = [runner(paths, token) for _ in range(REPEATS)]
            mean = statistics.mean(times)
            rows.append({"files": size, "mode": mode, "mean_seconds": round(mean, 3),
                         "min_seconds": round(min(times), 3), "max_seconds": round(max(times), 3)})
            print(f"{size:>2} files  {mode:<10}  mean {mean:6.2f} s   (min {min(times):.2f}, max {max(times):.2f})")

    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print("\nSpeed-up (sequential mean / parallel mean):")
    for size in BATCH_SIZES:
        seq = next(r["mean_seconds"] for r in rows if r["files"] == size and r["mode"] == "sequential")
        par = next(r["mean_seconds"] for r in rows if r["files"] == size and r["mode"] == "parallel")
        print(f"{size:>2} files  {seq / par:4.1f}x")
    print(f"\nSaved to {OUTPUT}")


if __name__ == "__main__":
    main()
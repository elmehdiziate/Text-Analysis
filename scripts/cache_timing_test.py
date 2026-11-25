import csv
import glob
import os
import statistics
import subprocess
import sys
import time
import uuid

import requests


ANALYSER_URL = os.environ.get("ANALYSER_URL", "https://text-analyser-371557000335.europe-west2.run.app")
SAMPLE_DIR = os.environ.get("SAMPLE_DIR", "../sample_texts")
OUTPUT = "docs/cache_timing.csv"


def get_token():
    if ANALYSER_URL.startswith("http://localhost"):
        return None
    gcloud = "gcloud.cmd" if sys.platform == "win32" else "gcloud"
    return subprocess.run([gcloud, "auth", "print-identity-token"],
                          capture_output=True, text=True, check=True).stdout.strip()


def send(filename, data, token):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    start = time.perf_counter()
    response = requests.post(ANALYSER_URL, files={"file": (filename, data)},
                             data={"source": "benchmark"}, headers=headers, timeout=120)
    round_trip = time.perf_counter() - start
    response.raise_for_status()
    body = response.json()
    # round trip = what the user waits for; server = time spent inside the analyser
    return body["cached"], round_trip, body["seconds"]


def main():
    books = sorted(glob.glob(os.path.join(SAMPLE_DIR, "*.txt")))
    if not books:
        sys.exit(f"No .txt files found in {SAMPLE_DIR}")
    token = get_token()
    run_id = uuid.uuid4().hex[:8]

    # Warm-up so the first book is not slowed down by a cold start
    with open(books[0], "rb") as file:
        send("warmup.txt", file.read(), token)

    rows = []
    for path in books:
        name = os.path.basename(path)
        with open(path, "rb") as file:
            data = file.read() + f"\nbenchmark {run_id}\n".encode()

        fresh = send(name, data, token)
        cached = send(name, data, token)
        renamed = send("renamed_" + name, data, token)

        rows.append({
            "file": name,
            "size_kb": round(len(data) / 1024),
            "fresh_cached_flag": fresh[0], "fresh_round_trip": round(fresh[1], 3), "fresh_server": round(fresh[2], 3),
            "hit_cached_flag": cached[0], "hit_round_trip": round(cached[1], 3), "hit_server": round(cached[2], 3),
            "renamed_cached_flag": renamed[0], "renamed_round_trip": round(renamed[1], 3),
        })
        print(f"{name[:32]:32} fresh {fresh[1]:5.2f} s  cached {cached[1]:5.2f} s  "
              f"renamed {renamed[1]:5.2f} s  flags {fresh[0]}/{cached[0]}/{renamed[0]}")

    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    fresh_mean = statistics.mean(r["fresh_round_trip"] for r in rows)
    hit_mean = statistics.mean(r["hit_round_trip"] for r in rows)
    fresh_server = statistics.mean(r["fresh_server"] for r in rows)
    hit_server = statistics.mean(r["hit_server"] for r in rows)
    flags_ok = all(not r["fresh_cached_flag"] and r["hit_cached_flag"] and r["renamed_cached_flag"] for r in rows)

    print(f"\nMean round trip: fresh {fresh_mean:.3f} s, cached {hit_mean:.3f} s "
          f"({fresh_mean / hit_mean:.1f}x faster)")
    print(f"Mean time inside the analyser: fresh {fresh_server:.3f} s, cached {hit_server:.3f} s "
          f"({fresh_server / hit_server:.1f}x faster)")
    print(f"Fresh, then cached, then renamed copy cached for every book: {flags_ok}")
    print(f"Saved to {OUTPUT}")


if __name__ == "__main__":
    main()
"""Measure the classifier on synthetic requests (needs Ollama running)."""
import csv
import sys
import time

import ai

path = sys.argv[1] if len(sys.argv) > 1 else "synthetic_requests.csv"
with open(path, newline="", encoding="utf-8") as file:
    rows = list(csv.DictReader(file))

correct, start = 0, time.time()
for row in rows:
    got = ai.classify(row["text"])
    correct += got == row["expected"]
    if got != row["expected"]:
        print(f"WRONG expected={row['expected']} got={got}: {row['text']}")
print(f"{ai.MODEL} on {path}: {correct}/{len(rows)} correct in {time.time() - start:.1f} s")

"""Lines against text, job by job: python3 bench/edit_stats.py MODEL

The range comes from resampling the jobs, so it says how much the answer depends on which
jobs we happened to pick. A ratio below 1 means line edits used less.
"""
import collections
import json
import pathlib
import random
import statistics
import sys

rows = [json.loads(l) for l in (pathlib.Path(__file__).parent / "results" / f"{sys.argv[1]}.jsonl").read_text().splitlines()]
by = collections.defaultdict(lambda: collections.defaultdict(list))
for r in rows:
    by[r["job"]][r["side"]].append(r)
jobs = [j for j in by if len(by[j]) == 2]


def ratio(some, k):
    total = lambda side: sum(statistics.mean(k(r) for r in by[j][side]) for j in some)
    return total("lines") / total("text")


output = lambda r: r["out"] + r["thinking"]
rng = random.Random(1)
print(f"{len(rows)} runs, {len(jobs)} jobs; passed: " + ", ".join(f"{s} {sum(r['passed'] for r in rows if r['side'] == s)}/{sum(r['side'] == s for r in rows)}" for s in ("text", "lines")))
for name, k in (("output, all", output), ("output, visible", lambda r: r["out"]), ("thinking", lambda r: r["thinking"]), ("input", lambda r: r["in"]),
                ("steps", lambda r: r["steps"]), ("cost", lambda r: r["usd"]), ("seconds", lambda r: r["seconds"])):
    spread = sorted(ratio([rng.choice(jobs) for _ in jobs], k) for _ in range(4000))
    print(f"{name:16} {ratio(jobs, k):.2f}  (95% range {spread[100]:.2f} to {spread[3899]:.2f})")
kinds = collections.defaultdict(list)
for j in jobs:
    kinds[by[j]["text"][0]["kind"]].append(j)
for kind, some in kinds.items():
    print(f"  {kind:12} {len(some)} jobs, output {ratio(some, output):.2f}")
print("line edits used less output on", sum(statistics.mean(map(output, by[j]["lines"])) < statistics.mean(map(output, by[j]["text"])) for j in jobs), "of", len(jobs), "jobs")
for s in ("text", "lines"):
    x = [r for r in rows if r["side"] == s]
    print(f"{s}: {sum(r['refused'] for r in x)} of {sum(r['edits'] for r in x)} edits refused, {sum(r['edits'] == 0 for r in x)} runs never used edit")

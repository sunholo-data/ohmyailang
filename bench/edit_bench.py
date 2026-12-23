"""Compares edit tactics with a real model. This spends money, up to --cap across all results.

    OPENAI_API_KEY=... python3 bench/edit_bench.py --model gpt-6-luna --cap 1.00 [--runs 3] [--jobs REGEX]
    python3 bench/edit_bench.py --report

macOS only: each run is confined by sandbox-exec. It cannot read your home folder or write
outside its own temporary folder. Results go to bench/results/MODEL.jsonl, one line per run.
"""
import argparse
import collections
import concurrent.futures
import json
import os
import pathlib
import random
import re
import shutil
import signal
import statistics
import subprocess
import tempfile
import threading
import time

import edit_jobs

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULTS = ROOT / "bench" / "results"
KEYS = {"gpt": "OPENAI_API_KEY", "claude": "ANTHROPIC_API_KEY"}
# Dollars per million tokens: input counted at the cache-write price (the most it can cost),
# cached input, output. Long prompts cost more; `long` is the largest multiple.
PRICES = {"gpt-6-luna": dict(input=0.125, cached=0.01, output=0.50, long=2),
          "claude-haiku-5-5": dict(input=0.125, cached=0.01, output=0.50, long=5)}
RESERVE = 0.08   # held for each run in progress, and charged if a run's usage can't be read
STEPS = 25
lock = threading.Condition()
running = 0


def cost(model, u):
    p = PRICES[model]
    usd = ((u["in"] - u["cached"]) * p["input"] + u["cached"] * p["cached"] + (u["out"] + u["thinking"]) * p["output"]) / 1e6
    return usd * (p["long"] if u["in"] > 100_000 else 1)


def rows():
    return [json.loads(l) for f in sorted(RESULTS.glob("*.jsonl")) for l in f.read_text().splitlines()]


def sandbox(work):
    home, exe = os.path.expanduser("~"), shutil.which("ailang")
    return f'''(version 1)(allow default)
(deny file-read* (subpath "{home}"))(allow file-read-metadata)
(allow file-read* (subpath "{ROOT}/ohmyailang") (subpath "{ROOT}/bin") (literal "{ROOT}/ailang.toml") (literal "{exe}") (literal "{os.path.realpath(exe)}"))
(deny file-write*)(allow file-write* (subpath "{work}") (subpath "/dev"))'''


def reserve(cap):
    """Hold money for one run. False when the cap leaves no room."""
    global running
    with lock:
        while sum(r["usd"] for r in rows()) + (running + 1) * RESERVE > cap:
            if not running:
                return False
            lock.wait()   # a run in progress may cost less than it holds back
        running += 1
        return True


def run(job, side, model, n):
    work = os.path.realpath(tempfile.mkdtemp(prefix="oma-bench-"))
    try:
        repo, home, tmp = (pathlib.Path(work, d) for d in ("repo", "home", "tmp"))
        for d in (repo / ".git", home, tmp):
            d.mkdir(parents=True)
        file = repo / job["file"]
        file.parent.mkdir(exist_ok=True)
        file.write_text(job["start"])
        key = KEYS[model.split("-")[0]]
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(tmp), key: os.environ[key]}
        t0 = time.time()
        p = subprocess.Popen(["sandbox-exec", "-p", sandbox(work), str(ROOT / "bin" / "oma"), "-m", model, "--edit", side, "--max-steps", str(STEPS),
                              f"In {job['file']}:\n\n{job['task']}"], cwd=repo, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            _, err = p.communicate(timeout=420)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGTERM)
            time.sleep(2)
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):  # already gone
                pass
            _, err = p.communicate()
        log = [json.loads(l) for f in home.glob(".oma/sessions/*/*.jsonl") for l in f.read_text().splitlines()]
        usage = [r["usage"] for r in log if "usage" in r]
        calls = [c for r in log for c in r.get("tool_calls") or []]
        said = {r["tool_call_id"]: r["content"] for r in log if r.get("role") == "tool"}
        edits = [c for c in calls if c["name"] == "edit"]
        sound = p.returncode == 0 and usage
        return {"job": job["id"], "kind": job["kind"], "side": side, "model": model, "run": n, "exit": p.returncode,
                "passed": edit_jobs.same(file.read_text(), job["want"], job["python"]) if file.exists() else False,
                "steps": len(usage), **{k: sum(u[k] for u in usage) for k in ("in", "cached", "out", "thinking")},
                "edits": len(edits), "refused": sum(said.get(c["id"], "").startswith("error:") for c in edits),
                "edit_chars": sum(len(c["arguments"]) for c in edits), "tools": dict(collections.Counter(c["name"] for c in calls)),
                "refusals": [said.get(c["id"], "")[:160] for c in edits if said.get(c["id"], "").startswith("error:")],
                "usd": round(sum(cost(model, u) for u in usage) + (0 if sound else RESERVE), 6), "seconds": round(time.time() - t0, 1),
                "error": "" if sound else err[-300:]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def report():
    groups = collections.defaultdict(list)
    for r in rows():
        if not (r["exit"] == 1 and r["steps"] == 0):   # the model never answered
            groups[r["model"], r["side"]].append(r)
    for (model, side), rs in sorted(groups.items()):
        mean = lambda k: statistics.mean(r[k] for r in rs)
        shell = sum(bool(r["passed"]) and r["edits"] == 0 for r in rs)
        print(f"{model:18} {side:6} {sum(r['passed'] for r in rs):3}/{len(rs):<3} passed | {mean('steps'):4.1f} steps | output {mean('out') + mean('thinking'):6.0f} ({mean('thinking'):.0f} thinking)"
              f" | edit args {mean('edit_chars'):5.0f} chars | refused {sum(r['refused'] for r in rs)}/{sum(r['edits'] for r in rs)} edits | {shell} passed without edit | ${mean('usd'):.4f} a run")
        kinds = collections.defaultdict(list)
        for r in rs:
            kinds[r["kind"]].append(r["passed"])
        print("    " + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in sorted(kinds.items())))
    print(f"spent, at most: ${sum(r['usd'] for r in rows()):.4f}")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--model", choices=PRICES)
    a.add_argument("--cap", type=float)
    a.add_argument("--runs", type=int, default=1)
    a.add_argument("--jobs", default="")
    a.add_argument("--parallel", type=int, default=6)
    a.add_argument("--report", action="store_true")
    a = a.parse_args()
    if a.report:
        return report()
    if not a.model or not a.cap:
        raise SystemExit("--model and --cap are needed: this spends money")
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{a.model}.jsonl"
    done = {(r["job"], r["side"], r["run"]) for r in rows() if r["model"] == a.model}
    todo = [(j, s, n) for n in range(a.runs) for j in edit_jobs.jobs() if re.search(a.jobs, j["id"]) for s in ("text", "lines") if (j["id"], s, n) not in done]
    random.Random(1).shuffle(todo)
    todo.sort(key=lambda t: t[2])   # finish one round of every job before the next
    skipped = 0
    with concurrent.futures.ThreadPoolExecutor(a.parallel) as pool:
        def one(t):
            global running
            started = reserve(a.cap)
            r = None
            try:
                r = started and run(t[0], t[1], a.model, t[2])
                return r
            finally:   # record the cost before giving back what was held for it
                with lock:
                    if r:
                        with out.open("a") as f:
                            f.write(json.dumps(r) + "\n")
                    if started:
                        running -= 1
                    lock.notify_all()
        for r in pool.map(one, todo):
            skipped += not r
    if skipped:
        print(f"stopped at the cap: {skipped} runs not started")
    report()


if __name__ == "__main__":
    main()

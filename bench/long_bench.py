"""Compares ways to do a job too long for a small context. This spends money, up to --cap across all results.

    OPENAI_API_KEY=... python3 bench/long_bench.py --model gpt-6-luna --cap 1.00 [--runs 3]
    python3 bench/long_bench.py --report

macOS only: each run is confined by sandbox-exec, as in edit_bench.py. Results go to bench/results/long-MODEL.jsonl.
"""
import argparse
import collections
import concurrent.futures
import json
import os
import pathlib
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time

import long_jobs
from edit_bench import KEYS, PRICES, RESULTS, ROOT, cost, sandbox

SMALL = 24_000
# (limit in tokens, more flags, more words). Results also hold one run of "whole" and "compact" with helpers allowed but not
# asked for ("-free"): both models used them anyway, so those two sides now turn them off.
SIDES = {"whole": (200_000, ["--no-helpers"], ""),     # all of it fits
         "compact": (SMALL, ["--no-helpers"], ""),     # old results have to be left out, or summed up
         "helpers": (SMALL, [], "\n\nHand the files out to helpers.")}
PER_RUN = 0.10    # a run is stopped when it has cost this much, and this much is held for each one in progress
MINUTES = 15
lock = threading.Condition()
running = 0


def rows():
    return [json.loads(l) for f in sorted(RESULTS.glob("long-*.jsonl")) for l in f.read_text().splitlines()]


def sessions(home):
    """(is it a helper's, its lines) for each session so far."""
    for f in sorted(home.glob(".oma/sessions/**/*.jsonl")):
        lines = []
        for l in f.read_text().splitlines():
            try:
                lines.append(json.loads(l))
            except ValueError:  # still being written
                pass
        yield ".helpers" in str(f), lines


def spent(model, home):
    return sum(cost(model, l["usage"]) for _, ls in sessions(home) for l in ls if "usage" in l)


def stop(p):
    for s in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, s)
        except (ProcessLookupError, PermissionError):  # already gone
            return
        time.sleep(1)


def run(model, side, n):
    work = os.path.realpath(tempfile.mkdtemp(prefix="oma-long-"))
    try:
        repo, home, tmp = (pathlib.Path(work, d) for d in ("repo", "home", "tmp"))
        for d in (repo / ".git", repo / "lib", home / ".ailang/cache", tmp):
            d.mkdir(parents=True)
        shutil.copytree(pathlib.Path.home() / ".ailang/cache/registry", home / ".ailang/cache/registry")
        start, right, wrong = long_jobs.job(n + 1)   # run n is the same job for every side and model
        for name, text in start.items():
            (repo / "lib" / f"{name}.py").write_text(text)
        context, flags, extra = SIDES[side]
        key = KEYS[model.split("-")[0]]
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(tmp), "PYTHONDONTWRITEBYTECODE": "1", key: os.environ[key]}
        t0, why = time.time(), ""
        with open(f"{work}/err", "w") as err:
            p = subprocess.Popen(["sandbox-exec", "-p", sandbox(work), str(ROOT / "bin" / "oma"), "-m", model, "--context", str(context), "--max-steps", "150", *flags, long_jobs.TASK + extra],
                                 cwd=repo, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
            while p.poll() is None:
                time.sleep(1)
                why = "money" if spent(model, home) > PER_RUN else "time" if time.time() - t0 > MINUTES * 60 else ""
                if why:
                    stop(p)
                    break
            p.wait()
        seconds = time.time() - t0
        now = {f.stem: f.read_text() for f in (repo / "lib").glob("*.py")}
        marked = subprocess.run(["sandbox-exec", "-p", sandbox(work), sys.executable, "-c", long_jobs.MARK], input=long_jobs.to_mark(right, now),
                                capture_output=True, text=True, timeout=120, env={"PATH": os.environ["PATH"]}, cwd=work)
        bad = set(json.loads(marked.stdout)) if marked.returncode == 0 else None
        report = repo / "REPORT.md"
        told = {l.strip(" -*`").replace("lib/", "").replace(".py", "") for l in report.read_text().splitlines() if l.strip()} if report.exists() else set()
        both = list(sessions(home))
        main = [l for h, ls in both if not h for l in ls]
        use = [l["usage"] for _, ls in both for l in ls if "usage" in l]
        mine = [l["usage"] for l in main if "usage" in l]
        wrong = set(wrong)
        return {"model": model, "side": side, "run": n, "exit": p.returncode, "stopped": why, "seconds": round(seconds, 1), "usd": round(sum(cost(model, u) for u in use), 6),
                "fixed": len(wrong - bad) if bad is not None else None, "of": len(wrong), "broke": len(bad - wrong) if bad is not None else None,
                "report_right": len(told & wrong), "report_wrong": len(told - wrong),
                "steps": len(use), **{k: sum(u[k] for u in use) for k in ("in", "cached", "out", "thinking")},
                "main_steps": len(mine), "main_peak": max((u["in"] for u in mine), default=0), "helpers": sum(h for h, _ in both),
                "left_out": sum("trim" in l for _, ls in both for l in ls), "summed_up": sum("cut" in l for _, ls in both for l in ls),
                "tools": dict(collections.Counter(c["name"] for _, ls in both for l in ls for c in l.get("tool_calls") or [])),
                "missed": sorted(wrong & (bad or set())), "error": pathlib.Path(work, "err").read_text()[-400:] if p.returncode else ""}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def report():
    groups = collections.defaultdict(list)
    for r in rows():
        groups[r["model"], r["side"]].append(r)
    for (model, side), rs in sorted(groups.items()):
        each = lambda k: " ".join(str(r[k]) for r in rs)
        mean = lambda k: statistics.mean(r[k] for r in rs)
        print(f"{model:17} {side:8} fixed {each('fixed'):9} of 18 | broke {each('broke'):6} | in the report {each('report_right'):9} right, {each('report_wrong')} wrong | {mean('usd') * 100:.2f} cents"
              f" | {mean('seconds'):.0f} s | main peak {mean('main_peak'):.0f} | in {mean('in'):.0f}, cached {mean('cached') / max(1, mean('in')):.0%}, out {mean('out') + mean('thinking'):.0f}"
              f" | helpers {each('helpers')} | left out {each('left_out')}, summed up {each('summed_up')} | stopped {[r['stopped'] or r['exit'] for r in rs]}")
    print(f"spent, at most: ${sum(r['usd'] for r in rows()):.4f}")


def main():
    global running
    a = argparse.ArgumentParser()
    a.add_argument("--model", choices=PRICES)
    a.add_argument("--cap", type=float)
    a.add_argument("--runs", type=int, default=1)
    a.add_argument("--report", action="store_true")
    a = a.parse_args()
    if a.report:
        return report()
    if not a.model or not a.cap:
        raise SystemExit("--model and --cap are needed: this spends money")
    done = {(r["model"], r["side"], r["run"]) for r in rows()}
    todo = [(s, n) for n in range(a.runs) for s in SIDES if (a.model, s, n) not in done]

    def one(t):
        global running
        with lock:
            while sum(r["usd"] for r in rows()) + (running + 1) * PER_RUN > a.cap:
                if not running:
                    print("not started, for the cap:", *t)
                    return
                lock.wait()
            running += 1
        r = None
        try:
            r = run(a.model, *t)
        finally:
            with lock:
                if r:
                    with (RESULTS / f"long-{a.model}.jsonl").open("a") as f:
                        f.write(json.dumps(r) + "\n")
                running -= 1
                lock.notify_all()
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(one, todo))
    report()


if __name__ == "__main__":
    main()

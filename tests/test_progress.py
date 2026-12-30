"""The harness says when the model goes round in circles, and `oma replay` tries limits on a session that already happened."""
import json
import shutil
import subprocess

from test_compact import LIMIT, big, noted, read
from test_oma import OMA, oma  # noqa: F401  (the fixture)
from stub_model import limit

CIRCLES = "You are going round in circles"


def told(oma, words):
    """How many times each request holds these words."""
    return [json.dumps(r["messages"]).count(words) for r in oma.stub.seen]


def test_reading_the_same_again_and_again_is_noticed(oma):
    big(oma, "a", lines=200)
    (oma.dir / "a").write_text("".join(f"a line {i} with quite a few more words than forty characters\n" for i in range(60)))
    assert oma([read("a")] * 33 + [{"say": "ok"}], "go") == 0, oma.err
    counts = told(oma, CIRCLES)
    assert counts[:30] == [0] * 30 and counts[30:] == [1] * 4, counts
    assert "a (30 times)" in json.dumps(oma.stub.seen[30]) and "it has been told" in oma.err


def test_a_job_that_writes_is_left_alone(oma):
    (oma.dir / "a").write_text("".join(f"a line {i} with quite a few more words than forty characters\n" for i in range(60)))
    write = {"tools": [["write", {"path": "out", "content": "x"}]]}
    assert oma([read("a")] * 20 + [write] + [read("a")] * 14 + [{"say": "ok"}], "go") == 0, oma.err
    assert sum(told(oma, CIRCLES)) == 0


def test_throwaway_scripts_bring_up_tools_only_if_it_may_make_them(oma):
    script = [{"tools": [["bash", {"command": f"python3 -c 'print({i})'"}]]} for i in range(9)] + [{"say": "ok"}]
    assert oma(script, "--own-tools", "go") == 0, oma.err
    assert told(oma, "throwaway scripts") == [0] * 8 + [1] * 2
    assert oma(script, "go") == 0 and sum(told(oma, "throwaway scripts")) == 0


def test_after_room_was_made_it_hears_what_it_did(oma):
    big(oma, "a", "b")
    assert oma([read("a"), read("b", **{"in": 2200}), noted(), {"say": "ok"}], *LIMIT, "go") == 0, oma.err
    assert told(oma, "Counted by the harness") == [0, 0, 0, 1]
    assert "3 of at most 200 steps used" in json.dumps(oma.stub.seen[3])


def replay(oma, *args):
    p = subprocess.run([shutil.which("sh"), OMA, "replay", *args], cwd=oma.dir, env={"PATH": __import__("os").environ["PATH"], "HOME": str(oma.home)}, capture_output=True, text=True, timeout=limit(60))
    return p.returncode, p.stdout, p.stderr


def test_replay_compares_limits_and_changes_nothing(oma):
    assert replay(oma)[0] == 1 and "no session yet" in replay(oma)[2]
    big(oma, "a", "b")
    assert oma([read("a"), read("b", **{"in": 2200}), noted(), {"say": "ok"}], *LIMIT, "go") == 0, oma.err
    before = oma.sessions()[0].read_bytes()
    code, out, err = replay(oma, "--context", "3000", "--context", "90000", "--events")
    assert code == 0, err
    rows = {l[:34].strip(): l[34:].split() for l in out.splitlines()[:9]}
    assert rows["Steps"] == ["4"] * 3 and rows["Old results left out"][0] == "1" and rows["Old results left out"][2] == "0"
    assert "with a limit of 90,000:\n  never" in out and "left out 2 results" in out
    assert oma.sessions()[0].read_bytes() == before and len(oma.sessions()) == 1
    assert replay(oma, str(oma.sessions()[0]))[0] == 0
    assert replay(oma, "--context", "x")[0] == 1 and replay(oma, "nothing.jsonl")[0] == 1

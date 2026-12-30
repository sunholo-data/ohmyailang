"""`oma usage` adds up what the saved conversations used."""
import json
import os
import shutil
import subprocess

from stub_model import limit
from test_oma import OMA, oma  # noqa: F401  (the fixture)


def usage(oma, *args, **env):
    p = subprocess.run([shutil.which("sh"), OMA, "usage", *args], cwd=oma.dir, env={"PATH": os.environ["PATH"], "HOME": str(oma.home), **env}, capture_output=True, text=True, timeout=limit(60))
    return p.returncode, [l.split() for l in p.stdout.splitlines()], p.stderr


def test_usage_adds_up_real_conversations_and_changes_nothing(oma):
    assert usage(oma)[:2] == (0, [["Nothing", "was", "used", "yet."]])
    # The stub says 60 of the input was cached, and answers with 10 tokens, thinking included.
    assert oma([{"tools": [["bash", {"command": "true"}]], "in": 1000}, {"say": "ok", "in": 2000}], "-m", "gpt-6-luna", "go", OPENAI_API_KEY="fake") == 0, oma.err
    assert oma([{"say": "ok", "in": 500}], "-m", "gpt-unknown", "go", OPENAI_API_KEY="fake") == 0, oma.err
    before = {f: f.read_bytes() for f in oma.sessions()}
    code, rows, err = usage(oma, "--by", "model", "--here")
    assert code == 0 and not err, err
    assert rows[1] == ["gpt-6-luna", "2", "3,000", "120", "20", "$0.0003"] and rows[2] == ["gpt-unknown", "1", "500", "60", "10", "?"]
    assert rows[3] == ["All", "3", "3,500", "180", "30", "$0.0003+"]
    assert {f: f.read_bytes() for f in oma.sessions()} == before

    (oma.home / ".oma" / "prices").write_text("gpt-unknown 1000 1000 1000\nnonsense\n")
    code, rows, err = usage(oma, "--by", "model")
    assert "$0.5100" in (rows[1][-1], rows[2][-1])
    assert "not a price in ~/.oma/prices: nonsense" in err


def test_usage_counts_days_where_you_are(oma):
    d = oma.home / ".oma" / "sessions" / "-x"
    d.mkdir(parents=True)
    lines = [{"model": "m", "cwd": "/x"}, {"usage": {"in": 7, "out": 1}, "timestamp": "2026-12-29T23:30:00Z"}]
    (d / "1.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines))
    assert usage(oma, TZ="UTC")[1][1][0] == "2026-12-29" and usage(oma, TZ="Europe/Copenhagen")[1][1][0] == "2026-12-30"
    assert usage(oma, "--to", "2026-12-29", TZ="Europe/Copenhagen")[1][0][0] == "Nothing" and usage(oma, "--here")[1][0][0] == "Nothing"
    assert "needs a day" in usage(oma, "--from", "x")[2] and usage(oma, "--by", "x")[0] == 1 and "usage: oma usage" in usage(oma, "--what")[2]

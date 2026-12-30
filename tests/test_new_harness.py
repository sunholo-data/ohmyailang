"""`oma new-harness` makes a harness of your own. What it can hold is tested in the package."""
import os
import pathlib
import subprocess
from stub_model import limit

BIN = pathlib.Path(__file__).parent.parent / "bin/oma"


def test_makes_a_harness_that_starts(tmp_path):
    env = {"PATH": os.environ["PATH"], "AILANG_MCP_URL": "http://127.0.0.1:9/", "HOME": os.environ["HOME"], "OPENAI_API_KEY": "k"}
    def run(*a):
        return subprocess.run([str(x) for x in a], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=limit(55), stdin=subprocess.DEVNULL)

    made = run(BIN, "new-harness", "tidy", "--only", "undo")
    assert made.returncode == 0 and "./tidy/tidy" in made.stdout, made.stdout + made.stderr
    listed = run(tmp_path / "tidy/tidy", "--models")
    assert listed.returncode == 0 and "luna" in listed.stdout, listed.stdout + listed.stderr
    again = run(BIN, "new-harness", "tidy")
    assert again.returncode == 1 and "already there" in again.stdout

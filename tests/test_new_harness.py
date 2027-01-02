"""`oma new-harness` makes a harness of your own. What it can hold is tested in the package."""
import json
import os
import pathlib
import subprocess

from stub_model import limit
from test_oma import oma  # noqa: F401  (the fixture)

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


def example():
    """The tool that the skill shows, as the model would write it."""
    said = (BIN.parent.parent / "skills/make-harness/SKILL.md").read_text()
    return "\n".join(line[3:] for line in said.split("```ailang\n", 1)[1].split("   ```", 1)[0].splitlines()) + "\n"


def test_the_model_makes_a_harness_with_a_tool_that_holds(oma):
    wrong = example().replace("(1, 4), 25", "(1, 4), 20")
    assert wrong != example()
    write = lambda path, text: {"tools": [["write", {"path": path, "content": text}]]}
    build = {"tools": [["bash", {"command": f"{BIN} new-harness --from counter-recipe"}]]}
    assert oma([
        {"tools": [["skill", {"name": "make-harness"}]]},
        write("counter-recipe/harness.json", json.dumps({"name": "counter", "about": "You count things.", "parts": ["undo"]})),
        write("counter-recipe/tools/count.ail", wrong), build,
        write("counter-recipe/tools/count.ail", example()), build,
        {"say": "Start it with counter/counter."},
    ], "make me a harness that counts lines") == 0, oma.err
    told, _, saved, refused, mended, built = oma.results()
    # Saving the tool already says so, and doesn't take the module's short name for a mistake.
    assert "percent_test_1 fails: test 0: expected 20, got 25" in saved and "MOD010" not in saved, saved
    assert "passed, 1 contract proved" in mended, mended
    assert "harness.json" in told
    assert "percent_test_1 fails: test 0: expected 20, got 25" in refused and "Done" not in refused, refused
    assert "count_lines (FS); " in built and "passed, 1 contract proved" in built and "Start it with ./counter/counter" in built, built
    assert (oma.dir / "counter/tools/count.ail").read_text() == example()

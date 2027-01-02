"""`oma new-harness` makes a harness of your own. What it can hold is tested in the package."""
import json
import os
import pathlib
import re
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


def test_every_part_together_can_be_fetched_and_compiled(tmp_path):
    """From the registry, as for anyone: its packages must be published, and agree on the versions of each other."""
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
    made = subprocess.run([str(BIN), "new-harness", "full", "--all"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=limit(100), stdin=subprocess.DEVNULL)
    assert made.returncode == 0 and "it checks" in made.stdout, made.stdout + made.stderr
    code = (tmp_path / "full/main.ail").read_text()
    assert all(f"pkg/sunholo/{p}/" in code for p in ("documents", "web_pages", "mcp_servers", "background_jobs", "progress", "context", "usage"))


def example():
    """The tool that the skill shows, as the model would write it."""
    said = (BIN.parent.parent / "skills/make-harness/SKILL.md").read_text()
    return "\n".join(line[3:] for line in said.split("```ailang\n", 1)[1].split("   ```", 1)[0].splitlines()) + "\n"


def write(path, text):
    return {"tools": [["write", {"path": path, "content": text}]]}


def make(**more):
    return {"tools": [["make_harness", {"recipe": "counter-recipe", **more}]]}


def counts(text, n):
    return {"why": f"Counting to {n}", "tool": "count_lines", "arguments": {"path": "n.txt"}, "files": {"n.txt": text}, "expect": f"{n} lines"}


GOOD = [counts("a\n\nb", "2"), counts("a\nb\nc", "3"), counts("", "0")]


def asks(oma, words="You are the examiner"):
    """What the examiner was sent, each time."""
    return [b for b in oma.stub.seen if words in json.dumps(b)]


def marker(body):
    """Marks as a careful reader would: the lines that aren't empty must be as many as expected."""
    shown = lambda answer: (re.findall(r"(\d+) not empty", answer) or answer.split())[:1]
    said = body["messages"][-1]["content"]
    found = re.findall(r'<example n="(\d+)">.*?expected: (\d+) lines\nthe tool said:\n(.*?)\n', said, re.S)
    assert found, said
    return "Comparing [1].\n" + json.dumps([{"n": int(n), "because": f"it is {want}", "mark": "right" if shown(answer) == [want] else "wrong"} for n, want, answer in found])


def maker(*turns, exams):
    """The model that builds takes its turns. The examiner, who is asked in between, has its own, and so has whoever marks."""
    turns, exams = list(turns), list(exams)

    def script(body):
        sent = json.dumps(body)
        if "You are the examiner" in sent:
            e = exams.pop(0)
            return {"say": e if isinstance(e, str) else "Let me see.\n" + json.dumps(e)}
        return {"say": marker(body)} if "Mark each answer" in sent else turns.pop(0)
    return script


RECIPE = [{"tools": [["skill", {"name": "make-harness"}]]}, write("counter-recipe/harness.json", json.dumps({"name": "counter", "about": "You count things.", "parts": ["undo"]}))]


def test_the_model_makes_a_harness_with_a_tool_that_holds(oma):
    wrong = example().replace("(1, 4), 25", "(1, 4), 20")
    assert wrong != example()
    assert oma(maker(
        *RECIPE, write("counter-recipe/tools/count.ail", wrong), make(), write("counter-recipe/tools/count.ail", example()), make(),
        {"say": "Start it with counter/counter."}, exams=[GOOD],
    ), "make me a harness that counts lines") == 0, oma.err
    told, _, saved, refused, mended, built = oma.results()
    # Saving the tool already says so, and doesn't take the module's short name for a mistake.
    assert "percent_test_1 fails: test 0: expected 20, got 25" in saved and "MOD010" not in saved, saved
    assert "passed, 1 contract proved" in mended, mended
    assert "harness.json" in told
    assert "percent_test_1 fails: test 0: expected 20, got 25" in refused and "Done" not in refused, refused
    assert "count_lines (FS); " in built and "passed, 1 contract proved" in built and "Start it with ./counter/counter" in built, built
    assert "3 right, 0 refused, 0 wrong" in built and "Counting to 2" in built, built
    assert (oma.dir / "counter/tools/count.ail").read_text() == example()
    assert "3 right" in (oma.dir / "counter/EXAMINED.md").read_text()
    # The examiner has the person's words and the tool's comment, but not the code, and nothing to look with.
    ask, = asks(oma)
    sent = json.dumps(ask)
    assert "make me a harness that counts lines" in sent and "count_lines" in sent and not ask.get("tools"), sent
    assert "foldl" not in sent and "readFile" not in sent and "percent" not in sent, sent
    assert "Let me see" not in oma.out


def test_a_tool_that_only_fits_its_own_tests_is_found_out(oma):
    fake = """module count

import std/fs (readFile)

-- Count the lines in a file.
export func count_lines(a: { path: string }) -> string ! {FS} = if readFile(a.path) == "x" then "1" else "3"
"""
    other = [counts("a", "1"), counts("a\nb\nc\nd", "4"), counts("q\n\n", "1")]
    assert oma(maker(
        *RECIPE, write("counter-recipe/tools/count.ail", fake), make(), {"tools": [["bash", {"command": f"{BIN} new-harness --from counter-recipe"}]]},
        write("counter-recipe/tools/count.ail", example()), make(), make(), {"say": "done"}, exams=[GOOD, other],
    ), "count lines") == 0, oma.err
    _, _, _, caught, around, _, built, same = oma.results()
    assert "1 right, 0 refused, 2 wrong" in caught and "expected: 2 lines" in caught and "it said: 3" in caught and "because: it is 2" in caught and "Nothing is made" in caught, caught
    assert "use the tool make_harness" in around
    # The old examples are tried again, and new ones come with them. Nothing is asked when nothing has changed.
    assert "6 right, 0 refused, 0 wrong" in built and "Done" in built, built
    assert "6 right" in same and len(asks(oma)) == 2, same
    # Marked: three examples, then the two that the mended tool answers in another way, then the three new ones.
    assert [json.dumps(b).count("the tool said:") for b in asks(oma, "Mark each answer")] == [3, 3, 3]


def test_an_examiner_that_is_mistaken_or_has_nothing_to_say(oma):
    mistaken = [counts("a", "7")] + GOOD
    assert oma(maker(
        *RECIPE, write("counter-recipe/tools/count.ail", example()), make(), make(objection="One line is 1, not 7"), {"say": "done"}, exams=[mistaken, "I looked around.", GOOD],
    ), "count lines") == 0, oma.err
    wrong, built = oma.results()[-2:]
    assert "expected: 7 lines" in wrong and "error:" in wrong, wrong
    assert "3 right, 0 refused, 0 wrong" in built and "Done" in built, built
    assert "One line is 1, not 7" in json.dumps(asks(oma)[1]) and len(asks(oma)) == 3


def test_without_examples_it_is_built_and_says_so(oma):
    assert oma(maker(*RECIPE, write("counter-recipe/tools/count.ail", example()), make(), {"say": "done"}, exams=["Hm.", "No."]), "count lines") == 0, oma.err
    built = oma.results()[-1]
    assert "NOT EXAMINED: the examiner sent no list of examples" in built and "Done" in built, built


def test_building_asks_first(oma):
    assert oma(maker(*RECIPE, make(), {"say": "done"}, exams=[]), "--ask", "count lines") == 0, oma.err
    assert "not allowed" in oma.results()[-1] or "nobody is there to ask" in oma.results()[-1], oma.results()[-1]
    assert not (oma.dir / "counter").exists()

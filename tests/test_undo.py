"""/undo and /redo, through the real command and a scripted model."""
import json

from test_helpers import split, tasks
from test_oma import oma  # noqa: F401  (the fixture)
from test_screen import screen  # noqa: F401  (the fixture)


def writes(*files, **more):
    return {"tools": [["write", {"path": p, "content": c}] for p, c in files], **more}


def test_the_last_message_is_undone_the_model_is_told_and_redo_brings_it_back(oma):
    a, b = oma.dir / "a", oma.dir / "b"
    a.write_text("a0\n")
    assert oma([{"tools": [["edit", {"path": "a", "old": "a0", "new": "a1"}]]}, writes(("b", "b1")), {"say": "ok"}], "change them") == 0, oma.err
    assert (a.read_text(), b.read_text()) == ("a1\n", "b1")
    assert oma([], "--resume", "/undo") == 0 and a.read_text() == "a0\n" and not b.exists()
    assert 'took back the changes for "change them"' in oma.err and "put back a" in oma.err and "removed b" in oma.err
    assert oma([{"say": "ok"}], "--resume", "what now?") == 0
    told, asked = [m["content"] for m in oma.stub.seen[0]["messages"] if m["role"] == "user"][-2:]
    assert "took back the file changes" in told and "a, b" in told and told.startswith("<harness>") and asked == "what now?"
    assert oma([], "--resume", "/redo") == 0 and (a.read_text(), b.read_text()) == ("a1\n", "b1")
    assert oma([], "--resume", "/redo") == 1 and "no undo to take back" in oma.err


def test_each_message_is_undone_by_itself_and_commands_are_not_covered(oma):
    assert oma([writes(("f", "1")), {"say": "ok"}], "one") == 0
    assert oma([writes(("f", "2")), {"tools": [["bash", {"command": "echo x > g"}]]}, {"say": "ok"}], "--resume", "two") == 0
    assert oma([], "--resume", "/undo") == 0 and (oma.dir / "f").read_text() == "1" and (oma.dir / "g").exists()
    assert oma([], "--resume", "/undo") == 0 and not (oma.dir / "f").exists()
    assert oma([], "--resume", "/undo") == 1 and "there is no change to undo" in oma.err


def test_what_helpers_changed_is_undone_with_the_message(oma):
    (oma.dir / "a").write_text("old")

    def helper(task, body):
        done = any(m["role"] == "tool" for m in body["messages"])
        return {"say": "did it"} if done else writes((task[3:], "new"))
    assert oma(split(tasks("a", "b"), helper), "go") == 0, oma.err
    assert (oma.dir / "a").read_text() == (oma.dir / "b").read_text() == "new"
    assert oma([], "--resume", "/undo") == 0 and (oma.dir / "a").read_text() == "old" and not (oma.dir / "b").exists()


def test_a_refused_edit_leaves_nothing_to_undo(oma):
    (oma.dir / "a").write_text("a0")
    assert oma([{"tools": [["edit", {"path": "a", "old": "nope", "new": "x"}]]}, {"say": "ok"}], "go") == 0
    assert oma([], "--resume", "/undo") == 1 and "there is no change to undo" in oma.err and (oma.dir / "a").read_text() == "a0"


def test_undo_on_the_screen(oma, screen):
    (oma.dir / "a").write_text("a0")
    s = screen([writes(("a", "a1")), {"say": "changed it"}])
    s.type("change a").enter().wait("changed it").rest()
    assert (oma.dir / "a").read_text() == "a1"
    s.type("/undo").enter().wait("put back a").rest()
    assert (oma.dir / "a").read_text() == "a0"

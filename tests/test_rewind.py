"""/rewind: back to before a message, in a new session, with the files."""
import json

from stub_model import limit
from test_oma import oma  # noqa: F401  (a fixture)
from test_screen import screen, tern  # noqa: F401  (fixtures)
from test_undo import writes


def asked(oma, request=-1):
    return [m["content"] for m in oma.stub.seen[request]["messages"] if m["role"] == "user"]


def three(oma):
    # Set up all three messages in one chat. The tests resume it in a fresh process.
    p = oma.start([
        writes(("f", "1")), {"say": "did one"},
        writes(("f", "2"), ("g", "x")), {"tools": [["bash", {"command": "echo x > h"}]]}, {"say": "did two"},
        writes(("f", "3")), {"say": "did three"},
    ])
    out, err = p.communicate("one\ntwo\nthree\n", timeout=limit(60))
    assert p.returncode == 0, err
    assert out.splitlines() == ["did one", "did two", "did three"]
    assert asked(oma) == ["one", "two", "three"]


def test_back_with_the_files_and_the_old_session_stays(oma):
    three(oma)
    old, = oma.sessions()
    assert oma([], "--resume", "/rewind") == 0 and "3  one\n" in oma.err and "1  three\n" in oma.err
    before = old.read_text()
    assert oma([], "--resume", "/rewind 2") == 0, oma.err
    assert (oma.dir / "f").read_text() == "1" and not (oma.dir / "g").exists() and (oma.dir / "h").exists()
    assert 'took back the changes for "three"' in oma.err and "Your message was: two" in oma.err
    assert old.read_text().startswith(before) and old.read_text().count("took back the file changes") == 2
    assert oma([{"say": "ok"}], "--resume", "another way") == 0
    sent = json.dumps(oma.stub.seen[-1]["messages"])
    assert "did one" in sent and "did two" not in sent and "did three" not in sent
    said = asked(oma)
    assert said[0] == "one" and "The person went back" in said[1] and "were taken back" in said[1] and said[2] == "another way"
    assert oma([], "--resume", "/undo") == 0 and not (oma.dir / "f").exists()  # what was done before that still can be undone


def test_redo_brings_the_files_back_in_the_new_session(oma):
    three(oma)
    assert oma([], "--resume", "/rewind 2") == 0
    assert oma([], "--resume", "/redo") == 0 and (oma.dir / "f").read_text() == "2" and (oma.dir / "g").exists()
    assert oma([], "--resume", "/redo") == 0 and (oma.dir / "f").read_text() == "3"


def test_keep_leaves_the_files(oma):
    three(oma)
    assert oma([], "--resume", "/rewind 2 keep") == 0 and (oma.dir / "f").read_text() == "3" and (oma.dir / "g").exists()
    assert oma([{"say": "ok"}], "--resume", "hm") == 0 and "The files were left as they are" in asked(oma)[1]


def test_wrong_numbers_change_nothing(oma):
    three(oma)
    for n in ("0", "4", "x"):
        assert oma([], "--resume", f"/rewind {n}") == 1 and "/rewind lists them" in oma.err
    assert len(oma.sessions()) == 1 and (oma.dir / "f").read_text() == "3"


def test_a_file_that_can_not_be_kept_stops_it(oma):
    three(oma)
    (oma.dir / "f").chmod(0)
    assert oma([], "--resume", "/rewind 1") == 1 and "the conversation stays where it was" in oma.err
    (oma.dir / "f").chmod(0o600)
    assert len(oma.sessions()) == 1 and (oma.dir / "f").read_text() == "3"


def test_sessions_from_before_this_keep_their_files(oma):
    three(oma)
    s, = oma.sessions()
    s.write_text("".join(l for l in s.read_text().splitlines(True) if '"typed"' not in l))
    assert oma([], "--resume", "/rewind 2") == 0 and "from before oma noted" in oma.err and (oma.dir / "f").read_text() == "3"


def test_on_the_screen_the_message_comes_back_to_change(oma, screen):
    s = screen([writes(("f", "1")), {"say": "did one"}, writes(("f", "2")), {"say": "did two"}, {"say": "a better two"}])
    s.type("one").enter().wait("did one").type("do two").enter().wait("did two")
    s.type("/rewind").enter().wait("2  one").type("/rewind 1").enter().wait("Went back to before that message.").wait("λ do two")
    assert (oma.dir / "f").read_text() == "1"
    s.type(" better").enter().wait("a better two")
    assert asked(oma)[-1] == "do two better" and "did two" not in json.dumps(oma.stub.seen[-1]["messages"])


def test_in_tern(oma, tern):
    s = tern([writes(("f", "1")), {"say": "did one"}])
    s.type("one").enter().wait("did one").type("/rewind 1").enter().wait("Went back to before that message.")
    assert not (oma.dir / "f").exists() and s.tree()["ed"][1]["text"] == "one"

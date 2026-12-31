"""/context: what the model is sent, by part, through the real command and a scripted model."""
import re

from test_oma import oma  # noqa: F401  (the fixture)
from test_screen import screen  # noqa: F401  (the fixture)
from test_skills import make


def size(text, name):
    return int(re.search(rf"^(?:oma:)? *{re.escape(name)} +([\d,]+) ", text, re.M)[1].replace(",", ""))


def test_context_by_part(oma):
    make(oma.home / ".claude/skills", "greet", "Use for greetings " * 10)
    make(oma.dir / ".agents/skills", "build", "Use to build")
    (oma.dir / "AGENTS.md").write_text("Be brief.\n")
    (oma.dir / "f").write_text("a line\n" * 50)
    assert oma([{"tools": [["read", {"path": "f"}]], "in": 4000}, {"say": "ok", "in": 5000}], "hi") == 0, oma.err
    assert oma([], "--resume", "/context") == 0, oma.err
    assert re.search(r"About 5,\d\d\d of [\d,]+ tokens", oma.err) and "a guess" not in oma.err
    assert "1 global, from ~/.claude/skills" in oma.err and "1 project, from " in oma.err
    assert size(oma.err, "results of read") > size(oma.err, "your messages") and "AGENTS.md" in oma.err
    groups = [size(oma.err, g) for g in ("Conversation", "Skills", "Tools", "Instructions", "Harness")]
    assert 4950 < sum(groups) < 5100, groups
    assert oma([], "--resume", "/context skills") == 0 and size(oma.err, "greet") > size(oma.err, "build")
    assert oma([], "--resume", "/context nonsense") == 0 and "with one of: conversation, skills, tools" in oma.err


def test_context_on_the_screen_before_the_first_message(oma, screen):
    s = screen([])
    s.type("/context").enter().wait("a guess until the model has replied")

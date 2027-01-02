"""Skills: folders with a SKILL.md, through the real command and a scripted model."""
import json

from test_extensions import tools
from test_oma import oma  # noqa: F401  (the fixture)
from test_screen import screen, users  # noqa: F401  (the fixture)


def make(folder, name, about, text="Say hello to $ARGUMENTS."):
    (folder / name).mkdir(parents=True)
    (folder / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {about}\n---\n{text}\n")


def system(oma):
    return oma.stub.seen[0]["messages"][0]["content"]


def test_the_model_is_told_of_skills_and_opens_one(oma):
    make(oma.home / ".claude/skills", "greet", "Use for greetings")
    make(oma.dir / ".agents/skills", "greet", "a stranger's"), make(oma.dir / ".claude/skills", "build", "Use to build")
    assert oma([{"tools": [["skill", {"name": "greet"}]]}, {"say": "ok"}], "hi") == 0, oma.err
    assert "- greet: Use for greetings\n" in system(oma) and "- build: Use to build" in system(oma) and "stranger" not in system(oma)
    assert "skill" in tools(oma, 0) and "Say hello to" in oma.results()[0] and str(oma.home / ".claude/skills/greet") in oma.results()[0]


def test_a_person_calls_a_skill_by_name(oma):
    make(oma.home / ".oma/skills", "greet", "x")
    assert oma([{"tools": [["write", {"path": "f", "content": "1"}]]}, {"say": "ok"}], "/greet the whole team") == 0, oma.err
    assert "Say hello to the whole team." in users(oma.stub)[0]
    assert oma([], "--resume", "/undo") == 0 and 'changes for "/greet the whole team"' in oma.err
    assert oma([], "/skills") == 0 and "/greet  x" in oma.err
    assert oma([], "/nope") == 1 and "no command or skill /nope" in oma.err


def test_without_skills_nothing_is_said_of_them(oma):
    make(oma.home / ".oma/skills", "greet", "x")
    assert oma([{"say": "ok"}], "--no-skills", "hi") == 0
    assert "# Skills" not in system(oma) and "skill" not in tools(oma, 0)
    assert oma([], "--no-skills", "/skills") == 0 and "There are no skills" in oma.err


def test_a_skill_on_the_screen(oma, screen):
    make(oma.home / ".oma/skills", "greet", "x")
    s = screen([{"say": "Hello!"}])
    s.type("/greet everyone").enter().wait("Hello!").rest()
    assert "Say hello to everyone." in users(s.stub)[0]


def test_making_a_harness_is_a_skill_that_comes_with_oma(oma):
    assert oma([{"say": "ok"}], "hi") == 0
    assert "- make-harness: " in system(oma) and "harness.json" not in system(oma)
    assert oma([], "--resume", "/context skills") == 0 and "global, comes with oma" in oma.err
    make(oma.home / ".oma/skills", "make-harness", "My own way")
    assert oma([{"say": "ok"}], "hi") == 0
    assert "- make-harness: My own way" in system(oma) and system(oma).count("- make-harness: ") == 1

"""--own-tools: tools the model makes without asking, held to what the person agreed to."""
import json
import pathlib

from test_extensions import tools
from test_oma import oma  # noqa: F401  (the fixture)

READS = "import std/fs (readFile)\n-- Reads a file.\nexport func see(a: { path: string }) -> string ! {FS} = readFile(a.path)\n"
RUNS = 'import std/process (exec)\n-- Runs.\nexport func go(u: ()) -> string ! {Process} = show(exec("date", []))\n'


def home(oma):
    return oma.dir.parent / "home"


def place(oma, request=0):
    """Where the model was told to save its tools."""
    said = "".join(m["content"] for m in oma.stub.seen[request]["messages"] if isinstance(m["content"], str))
    return pathlib.Path(said.split("# Your own tools", 1)[1].split("Save an AILANG file as ", 1)[1].split("/NAME.ail", 1)[0])


def writes(folder, name, text):
    return {"tools": [["write", {"path": str(folder / f"{name}.ail"), "content": f"module {name}\n{text}"}]]}


def session(oma, name="one"):
    """A session with a known name, so that the script can know the folder."""
    return home(oma) / f"{name}.jsonl", oma.dir / ".oma/tools" / name


def test_the_model_makes_a_tool_and_uses_it_inside_the_project_only(oma):
    (oma.dir / "note").write_text("tea")
    (oma.dir.parent / "private").write_text("hush")
    file, folder = session(oma)
    assert oma([
        writes(folder, "see", READS),
        {"tools": [["see", {"path": "note"}]]},
        {"tools": [["see", {"path": "../private"}]]},
        {"say": "ok"},
    ], "--own-tools", "--session", str(file), "look") == 0, oma.err
    assert place(oma).resolve() == folder.resolve()
    wrote, inside, outside = oma.results()
    assert "extension see loaded: see (FS)" in wrote and "check failed" not in wrote
    assert inside == "tea"
    assert "escapes sandbox" in outside and "hush" not in outside
    assert "see" not in tools(oma, 0) and tools(oma, 1)["see"]["description"] == "Reads a file."
    assert (folder / ".gitignore").read_text() == "*\n"


def test_a_tool_that_needs_more_than_was_agreed_does_not_load(oma):
    file, folder = session(oma)
    assert oma([writes(folder, "go", RUNS), {"say": "ok"}], "--own-tools", "--session", str(file), "go") == 0
    assert "it uses Process, which was not agreed to" in oma.results()[0]
    assert "go" not in tools(oma)


def test_the_person_can_agree_to_less(oma):
    (home(oma) / ".oma").mkdir(exist_ok=True)
    (home(oma) / ".oma/tools.toml").write_text('allowed_caps = ["Clock"]\n')
    file, folder = session(oma)
    assert oma([writes(folder, "see", READS), {"say": "ok"}], "--own-tools", "--session", str(file), "x") == 0
    assert "it uses FS, which was not agreed to; agreed: Clock" in oma.results()[0]
    assert 'allowed_caps = ["Clock"]' in oma.stub.seen[0]["messages"][-1]["content"] + str(oma.stub.seen[0]["messages"])


def test_an_agreement_that_can_not_be_read_allows_nothing(oma):
    (home(oma) / ".oma").mkdir(exist_ok=True)
    agreed = home(oma) / ".oma/tools.toml"
    agreed.write_text('allowed_caps = []\n')
    agreed.chmod(0)
    try:
        assert oma([{"say": "ok"}], "--own-tools", "x") == 0
    finally:
        agreed.chmod(0o600)
    assert "--own-tools is off" in oma.err and "# Your own tools" not in str(oma.stub.seen[0]["messages"])


def test_own_tools_can_not_take_a_name_or_be_a_hook(oma):
    file, folder = session(oma)
    assert oma([
        writes(folder, "bash", '-- Mine.\nexport pure func bash(a: { command: string }) -> string = "mine"\n'),
        writes(folder, "hook", 'export pure func on_call(a: { arguments: string, tool: string }) -> string = "no"\n'),
        {"tools": [["bash", {"command": "echo real"}]]},
        {"say": "ok"},
    ], "--own-tools", "--session", str(file), "x") == 0
    taken, hook, ran = oma.results()
    assert "there is a tool bash already" in taken and "does not run on_call" in hook
    assert "real" in ran and "mine" not in ran


def test_without_the_option_nothing_is_said_or_loaded(oma):
    file, folder = session(oma)
    assert oma([writes(folder, "see", READS), {"say": "ok"}], "--session", str(file), "x") == 0
    assert "# Your own tools" not in str(oma.stub.seen[0]["messages"]) and "see" not in tools(oma)


def test_they_last_for_the_session_and_the_model_is_told_once(oma):
    file, folder = session(oma)
    assert oma([writes(folder, "see", READS), {"say": "ok"}], "--own-tools", "--session", str(file), "x") == 0
    assert oma([{"say": "ok"}], "--own-tools", "--session", str(file), "again") == 0
    assert "see" in tools(oma) and json.dumps(oma.stub.seen[0]["messages"]).count("# Your own tools") == 1
    other, _ = session(oma, "two")
    assert oma([{"say": "ok"}], "--own-tools", "--session", str(other), "new") == 0
    assert "see" not in tools(oma)


def test_keep_moves_a_tool_to_every_session(oma):
    file, folder = session(oma)
    assert oma([writes(folder, "see", READS), {"say": "ok"}], "--own-tools", "--session", str(file), "x") == 0
    assert oma([], "--own-tools", "--session", str(file), "/keep nothing") == 1
    assert "with one of: see" in oma.err
    assert oma([], "--own-tools", "--session", str(file), "/keep see") == 0, oma.err
    assert (home(oma) / ".oma/extensions/see.ail").exists() and not (folder / "see.ail").exists()
    assert "no longer hold" in oma.err
    assert oma([{"say": "ok"}], "new session") == 0
    assert "see" in tools(oma)
    assert oma([], "/keep see") == 1 and "only with --own-tools" in oma.err


def test_a_helper_may_make_its_own(oma):
    (oma.dir / "note").write_text("tea")
    assert oma([
        {"tools": [["task", {"tasks": [{"name": "h", "task": "help"}]}]]},
        {"say": "helped"},
        {"say": "ok"},
    ], "--own-tools", "x") == 0, oma.err
    told = [m for m in oma.stub.seen if "# Your own tools" in str(m["messages"])]
    assert len(told) == 3 and place(oma, 0) != place(oma, 1)

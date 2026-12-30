"""Helpers: the `task` tool hands parts of a job to other oma processes."""
import json
import time

import pytest

from stub_model import limit
from test_models import mine
from test_oma import CLAUDE, GEMINI, GPT, oma  # noqa: F401  (the fixture)
from test_screen import ESC, screen, tern  # noqa: F401  (the fixtures)


def text(m):
    c = m.get("content") or ""
    return c if isinstance(c, str) else "".join(b.get("text") or str(b.get("content") or "") for b in c)


def said(body):
    """The first message from a person: what this agent was asked."""
    return next(text(m) for m in body.get("messages") or body["input"] if m.get("role") == "user" or m.get("type") == "user_input")


def names(body):
    return [(t.get("function") or t)["name"] for t in body["tools"]]


def split(tasks, helper, after=lambda body: {"say": "all done"}):
    """The main agent calls `task` once; `helper` answers for each helper, given its task and its request."""
    def script(body):
        first = said(body)
        if first.startswith("You are a helper"):
            return helper(first.split("\n\n", 1)[1], body)
        steps = body.get("messages") or body["input"]
        if any(m.get("role") == "tool" or m.get("type") in ("function_call_output", "function_result") or "tool_result" in json.dumps(m.get("content")) for m in steps):
            return after(body)
        return {"tools": [["task", {"tasks": tasks}]]}
    return script


def tasks(*ts):
    return [{"name": t, "task": f"do {t}"} for t in ts]


def helpers(oma):
    return [b for b in oma.stub.seen if said(b).startswith("You are a helper")]


@pytest.mark.parametrize("first", [".oma/AGENTS.md", ".codex/AGENTS.md", ".claude/CLAUDE.md", None])
def test_personal_instructions_before_project_for_main_and_helper(oma, first):
    files = [".oma/AGENTS.md", ".codex/AGENTS.md", ".claude/CLAUDE.md"]
    for name in files[files.index(first) if first else 0:]:
        path = oma.home / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"Personal rule in {name}")
    project = oma.dir / "CLAUDE.md"
    project.write_text("Project rule")
    env = {} if first else {"OMA_PERSONAL_INSTRUCTIONS": "off"}
    assert oma(split(tasks("a"), lambda t, b: {"say": "done"}), "go", **env) == 0, oma.err
    helper, = helpers(oma)
    for request in [oma.stub.seen[0], helper]:
        prompt = request["messages"][0]["content"]
        project_rule = f"# Instructions from {project}\nProject rule"
        assert project_rule in prompt
        assert prompt.count("Personal rule") == int(first is not None)
        if first:
            personal = f"# Instructions from {oma.home / first}\nPersonal rule in {first}"
            assert prompt.index(personal) < prompt.index(project_rule)


def test_answers_come_back_in_order(oma):
    def helper(task, body):
        time.sleep(0.5 if task == "do a" else 0)
        return {"say": f"did {task[3:]}"}
    assert oma(split(tasks("a", "b", "c"), helper), "go") == 0, oma.err
    assert oma.results() == ["## a\ndid a\n\n## b\ndid b\n\n## c\ndid c"]
    assert "3 helpers used 300 tokens in" in oma.err and "  b > done" in oma.err and oma.out.strip() == "all done"
    main, = oma.sessions()  # the helpers' are kept apart, so --resume can't pick one
    kept = sorted(main.parent.glob("*.helpers/*.jsonl"))
    assert len(kept) == 3 and all(sum("do " + n in k.read_text() for n in "abc") == 1 for k in kept)
    assert oma([{"say": "ok"}], "--resume", "more") == 0 and "do a" in json.dumps(oma.stub.seen[0]["messages"])


@pytest.mark.parametrize("keys", [GPT, CLAUDE, GEMINI], ids=["openai", "claude", "gemini"])
def test_with_our_own_providers(oma, keys):
    assert oma(split(tasks("a", "b"), lambda t, b: {"say": f"did {t[3:]}"}), "go", **keys) == 0, oma.err
    assert "## a\\ndid a\\n\\n## b\\ndid b" in json.dumps(oma.stub.seen[-1]) and len(helpers(oma)) == 2


def test_helpers_work_at_once_but_only_four(oma):
    now, most = [0], [0]

    def helper(task, body):
        now[0] += 1
        most[0] = max(most[0], now[0])
        end = time.time() + limit(10)
        while most[0] < 4 and time.time() < end:  # until four are here, however slowly they start
            time.sleep(0.05)
        time.sleep(0.5)  # and long enough for a fifth to show itself
        now[0] -= 1
        return {"say": "ok"}
    assert oma(split(tasks(*"abcdef"), helper), "go") == 0 and most[0] == 4 and len(helpers(oma)) == 6


def test_a_helper_works_in_the_folder_with_the_tools(oma):
    def helper(task, body):
        n = task[3:]
        return {"say": "written"} if any(m["role"] == "tool" for m in body["messages"]) else {"tools": [["write", {"path": f"{n}.txt", "content": n}], ["task", {"tasks": tasks("x")}]]}
    assert oma(split(tasks("a", "b"), helper), "go") == 0
    assert (oma.dir / "a.txt").read_text() == "a" and (oma.dir / "b.txt").read_text() == "b"
    assert "task" in names(oma.stub.seen[0]) and all("task" not in names(b) for b in helpers(oma))
    assert len(helpers(oma)) == 4 and "unknown" in str(helpers(oma)[-1]) or "no tool" in str(helpers(oma)[-1])


def test_a_failed_helper_does_not_stop_the_rest(oma):
    def helper(task, body):
        return {"status": 400, "why": "refused by the model"} if task == "do a" else {"say": "fine"}
    assert oma(split(tasks("a", "b"), helper), "go") == 0
    assert "## a (failed)" in oma.results()[0] and "refused by the model" in oma.results()[0] and "## b\nfine" in oma.results()[0]


def test_a_lost_helper_ends(oma):
    assert oma(split(tasks("a"), lambda t, b: {"tools": [["bash", {"command": "true"}]]}), "--max-steps", "3", "go") == 0
    assert "## a (failed)" in oma.results()[0] and "stopped after 3 steps" in oma.results()[0]


def test_wrong_calls_and_the_switch(oma):
    assert oma(split([{"name": "a", "task": "x", "model": "huge"}], None), "go") == 0
    assert oma.results()[0].startswith("error: task 1 asks for the model huge; the choices are luna, haiku") and len(oma.stub.seen) == 2
    assert oma([{"tools": [["task", {"tasks": tasks("a")}]]}, {"say": "ok"}], "--no-helpers", "go") == 0
    assert "task" not in names(oma.stub.seen[0]) and oma.results()[0].startswith("error:") and len(oma.stub.seen) == 2


def test_which_model_a_helper_gets(oma):
    ts = [{"name": "a", "task": "do a"}, {"name": "b", "task": "do b", "model": "big"}]
    used = lambda: sorted((said(b).split("\n\n")[1], b["model"]) for b in helpers(oma))
    mine(oma, "model big ollama:big\n")
    assert oma(split(ts, lambda t, b: {"say": "ok"}), "go") == 0 and used() == [("do a", "stub"), ("do b", "big")]
    mine(oma, "model big ollama:big\nmodel helper ollama:small\n")
    assert oma(split(ts, lambda t, b: {"say": "ok"}), "go") == 0 and used() == [("do a", "small"), ("do b", "big")]
    assert oma.stub.seen[-1]["model"] == "stub"


def test_flags_reach_the_helpers(oma):
    (oma.dir / "x.ail").write_text('module x\n-- Extra.\nexport pure func extra(a: { x: string }) -> string = a.x\n')
    script = split(tasks("a"), lambda t, b: {"say": "ok"})
    assert oma(script, "-e", "x.ail", "--edit", "lines", "go") == 0, oma.err
    assert "extra" in names(oma.stub.seen[0])
    assert "extra" in names(helpers(oma)[0]) and "tag" in json.dumps(helpers(oma)[0]["tools"])
    assert oma(script, "--no-extensions", "go") == 0 and "extra" not in names(helpers(oma)[0])


def long(task, body):
    return {"say": "word\n" * 300, "pace": 0.1} if any(m.get("type") == "function_call_output" for m in body["input"]) else {"tools": [["bash", {"command": f"echo {task[3:]}"}]]}


def test_helpers_on_the_screen(oma, screen):
    s = screen(split(tasks("one", "two"), long), **GPT)
    s.type("go").enter().wait("⬡ one  bash echo one").wait("⬡ two  bash echo two")
    s.wait(lambda: oma.stub.sent > 4).rest(0.3)
    s.type(ESC).wait("Stopped.")
    assert "⬡ one" not in s.now()
    # Nobody is listening any more. On a busy machine the helpers take a moment to end.
    counts = [oma.stub.sent]
    while len(counts) < 11 and counts[-1:] != counts[-2:-1]:
        s.rest(1)
        counts.append(oma.stub.sent)
    assert counts[-1] == counts[-2] and counts[-1] < 100, counts  # of 600
    assert "task one, two" in s.all() and "word" not in s.all()


def test_helper_tokens_count_but_do_not_fill_the_conversation(oma, screen):
    s = screen(split(tasks("a", "b"), lambda t, b: {"say": "did it", "in": 40000}, lambda b: {"say": "the end", "in": 500, "delay": 2}))
    s.type("go").enter().wait("80.1k in")
    assert " 0% full" in s.now()  # the helpers are done, and the main agent has not answered yet
    s.wait("the end").wait("80.6k in").rest()
    assert " 0% full" in s.now() and "⬡ a" not in s.now()


def test_helpers_in_tern(oma, tern):
    s = tern(split(tasks("one", "two"), long), **GPT)
    s.type("go").enter()
    shown = lambda: next(p for k, p, _ in s.tree().values() if p.get("role") == "oma.run" and k == "ansi")
    s.wait(lambda: s.tree() and shown().get("text") == "⬡ one  bash echo one\n⬡ two  bash echo two" and not shown()["hidden"])
    s.type(ESC).wait(lambda: shown()["hidden"])

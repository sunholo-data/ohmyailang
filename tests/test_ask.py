"""`oma --ask`: the person decides about commands, and about changes outside the project."""
import base64
import json
import os
import re

from test_acp import client, stop  # noqa: F401
from test_helpers import split, tasks
from test_mcp import config
from test_oma import oma  # noqa: F401
from test_own_tools import READS, session, writes
from test_screen import Screen, kinds, screen, tern  # noqa: F401

NO = "error: the person said no"


def call(*calls):
    return {"tools": list(calls)}


def results(stub, request=-1):
    return [m["content"] for m in stub.seen[request]["messages"] if m["role"] == "tool"]


def test_without_anyone_to_ask_only_what_is_safe_goes_ahead(oma):
    before = sorted((oma.dir / ".git").rglob("*"))
    away = oma.dir.parent / "away"
    away.mkdir()
    (oma.dir / "link").symlink_to(away)
    ext = oma.dir / "mine.ail"
    ext.write_text('module mine\n\n-- Says hello.\nexport func hello() -> string = "hello"\n')
    calls = [["write", {"path": "a.txt", "content": "x"}], ["read", {"path": "/etc/hosts"}], ["hello", {}],
             ["bash", {"command": "touch ran"}], ["write", {"path": "../away/up", "content": "x"}], ["write", {"path": "link/through", "content": "x"}], ["write", {"path": str(away / "full"), "content": "x"}],
             ["write", {"path": ".git/hooks/pre-commit", "content": "x"}], ["write", {"path": "mine.ail", "content": "x"}], ["write", {"path": ".mcp.json", "content": "{}"}]]
    assert oma([{"tools": calls}, {"say": "ok"}], "--ask", "-e", "mine.ail", "go") == 0, oma.err
    got = results(oma.stub)
    assert not any(NO in r for r in got[:3]) and got[2] == "hello" and all(r.startswith(NO) and "nobody is there" in r for r in got[3:]), got
    assert list(away.iterdir()) == [] and not (oma.dir / "ran").exists() and sorted((oma.dir / ".git").rglob("*")) == before and (oma.dir / "a.txt").exists()


def test_without_the_flag_nothing_is_asked(oma):
    assert oma([call(["bash", {"command": "touch ran"}]), {"say": "ok"}], "go") == 0 and (oma.dir / "ran").exists()


def test_the_screen_asks(oma, screen):
    long = "touch one # " + "word " * 700 + "THE-END"
    s = screen([call(["bash", {"command": long}]), call(["bash", {"command": "touch two"}]), call(["bash", {"command": "touch two"}]), call(["bash", {"command": "touch three"}]), {"say": "all done"}], "--ask")
    s.type("go").enter().wait("Allow?")
    s.rest()
    assert "THE-END" in s.now() and "Waiting for you" in s.now() and not (oma.dir / "one").exists()
    s.enter().rest()  # an empty line is no answer
    assert not (oma.dir / "one").exists()
    s.type("y").enter().wait("touch two")
    s.wait(lambda: "Allow?" in s.now().split("Allowed.")[-1])
    assert (oma.dir / "one").exists() and not (oma.dir / "two").exists()
    s.type("a").enter().wait("Enter: always allow it").rest()
    assert "[exactly this]" in s.now() and "[in this session]" in s.now() and not (oma.dir / "two").exists()
    s.enter().wait("touch three")
    s.wait(lambda: "Allow?" in s.now().split("Allowed in this session: touch two")[-1])
    assert (oma.dir / "two").exists()
    s.type("use make instead").enter().wait("all done")
    assert results(s.stub)[-1] == NO + ": use make instead" and not (oma.dir / "three").exists()
    s.rest().type("next message").enter().wait(lambda: s.stub.seen[-1]["messages"][-1]["content"] == "next message")


def question(s):
    """The node of the open question in Tern, and its text."""
    return next(((i, p, [c.get("text", "") for _, c, up in s.tree().values() if up == i]) for i, (k, p, _) in s.tree().items() if k == "tool" and p.get("status") == "ask"), None)


def test_tern_has_buttons_for_it(oma, tern):
    away = oma.dir.parent / "away.txt"
    s = tern([call(*[["bash", {"command": f"touch {n}"}] for n in ("one", "two", "three", "two")]), call(["write", {"path": "../away.txt", "content": "x\x1b[31m"}]), {"say": "all done"}], "--ask")
    s.type("go").enter()
    ids = []
    for act, name in (("allow", "one"), ("always", "two"), ("deny", "three")):
        s.wait(lambda: question(s) and f"touch {name}" in question(s)[2]).rest()
        ids.append(question(s)[0])
        s.enter().say(ev="action", id=ids[-1], act="toggle").rest()  # neither an empty line nor another click is an answer
        assert not (oma.dir / name).exists() and question(s)[0] == ids[-1]
        s.type("draft").say(ev="action", id=ids[-1], act=act)
        s.say(ev="action", id=ids[-1], act="allow")  # a second click is for a question that is gone
        s.wait(lambda: s.tree()[ids[-1]][1]["status"] != "ask").rest()
        assert s.tree()["ed"][1]["text"] == "draft"  # what is being typed stays
        s.type("\x7f" * 5).rest()
    s.wait(lambda: question(s) and "away.txt" in question(s)[1]["title"]).rest()
    assert (oma.dir / "one").exists() and (oma.dir / "two").exists() and not (oma.dir / "three").exists() and not away.exists() and "\x1b" not in question(s)[2][0]
    done = [s.tree()[i][1] for i in ids]
    assert [(p["approved"], p["target"]) for p in done] == [("once", "touch one"), ("session", "touch two"), ("denied", "touch three")] and done[2]["title"] == "Not allowed."
    last = question(s)[0]
    os.write(s.fd, b"y\r\x1b_tsp;e;" + json.dumps({"ev": "action", "sf": "oma", "id": last, "act": "deny"}).encode() + b"\x1b\\")  # the line came first
    s.wait(lambda: any("all done" in p["text"] for p in kinds(s, "md")))
    assert away.exists() and s.tree()[last][1]["approved"] == "once"


def told(s):
    """What the terminal was told that oma does, without repeats of the same."""
    return re.findall(rb"\x1b\]7501;state=([a-z]+(?::kind=[a-z]+)?)", s.raw)


def test_tern_is_told_who_is_waiting(oma, tern):
    s = tern([call(["bash", {"command": "true"}]), {"say": "all done"}, {"status": 400}, call(["bash", {"command": "sleep 20"}])], "--ask").rest()
    assert told(s) == []
    s.type("go").enter().wait(lambda: question(s)).rest()
    assert told(s) == [b"working", b"blocked:kind=permission"] and b"msg=" + base64.b64encode(b"Run this command?") in s.raw
    s.type("y").enter().wait(lambda: told(s)[-1] == b"done").rest()
    s.type("more").enter().wait(lambda: told(s)[-1] == b"error").rest()
    s.type("again").enter().wait(lambda: question(s)).rest().type("\x1b").wait(lambda: told(s)[-1] == b"idle").rest()
    s.type("\x04").wait(lambda: told(s)[-1] == b"clear")
    assert told(s) == [b"working", b"blocked:kind=permission", b"working", b"done", b"working", b"error", b"working", b"blocked:kind=permission", b"idle", b"clear"]


def test_a_stopped_run_takes_its_buttons_away(oma, tern):
    s = tern([call(["bash", {"command": "touch ran"}])], "--ask")
    s.type("go").enter().wait(lambda: question(s)).rest()
    i = question(s)[0]
    s.type("\x1b").wait(lambda: s.tree()[i][1]["status"] == "cancelled").say(ev="action", id=i, act="allow").rest()
    assert not (oma.dir / "ran").exists() and s.tree()["ed"][1]["text"] == ""


def test_a_card_cannot_answer_for_the_person(oma, tern):
    config(oma.home / ".oma/mcp.json", s="order")
    s = tern([call(["mcp__s__order", {}]), call(["bash", {"command": "touch ran"}]), call(["bash", {"command": "touch two"}]), {"say": "all done"}], "--ask")
    asked = lambda words: lambda: question(s) and words in json.dumps(question(s))
    s.type("go").enter().wait(asked("Use the tool")).type("y").enter().wait(asked("touch ran")).rest()
    s.type("y").say(ev="action", id=next(i for i, (k, _, _) in s.tree().items() if k == "button" and "p.w" not in i and "p.f" not in i), act="click").wait(lambda: "I pressed" in s.tree()["ed"][1]["text"]).rest()
    assert not (oma.dir / "ran").exists()  # the click sent nothing
    s.enter().wait(asked("touch two")).rest()  # and what it wrote is no yes, even behind one
    assert not (oma.dir / "ran").exists() and results(s.stub)[-1].startswith(NO + ": y\nI pressed")
    s.type("y").enter().wait(lambda: any("all done" in p["text"] for p in kinds(s, "md")))
    assert (oma.dir / "two").exists()


def test_stopping_withdraws_the_question(oma, screen):
    s = screen([call(["bash", {"command": "touch one"}]), {"say": "hi"}], "--ask")
    s.type("go").enter().wait("Allow?")
    s.type("\x1b").wait("Stopped.")
    s.rest().type("y").enter().wait(lambda: s.stub.seen[-1]["messages"][-1]["content"] == "y")
    assert not (oma.dir / "one").exists()


def test_a_plain_terminal_asks(oma):
    s = Screen(oma, [call(["bash", {"command": "touch one"}]), call(["bash", {"command": "touch two"}]), {"say": "all done"}], "--ask", "do it", ready="Allow?")
    try:
        assert not (oma.dir / "one").exists()
        s.type("y").enter().wait("touch two")
        s.wait(lambda: s.now().count("Allow?") == 2)
        s.type("n").enter().wait("all done")
        assert (oma.dir / "one").exists() and not (oma.dir / "two").exists()
    finally:
        s.kill()


def test_helpers_ask_too(oma, screen):
    def helper(task, body):
        return {"say": "did it"} if body["messages"][-1]["role"] == "tool" else call(["bash", {"command": f"touch {task[3:]}"}])
    s = screen(split(tasks("a", "b"), helper), "--ask")
    s.type("go").enter().wait("Allow?")
    s.rest(1.5)
    first = "a" if "a: Run this" in s.now() else "b"
    other = "ab".replace(first, "")
    assert f"{other}: Run this" not in s.now()
    s.type("y").enter().wait(f"{other}: Run this")
    s.type("n").enter().wait("all done")
    assert (oma.dir / first).exists() and not (oma.dir / other).exists()


def test_an_editor_is_asked(oma, client):
    c = client([call(["bash", {"command": "touch one"}]), call(["bash", {"command": "touch one"}]), call(["write", {"path": "/tmp/oma-none/x", "content": "new text"}]), {"say": "ok"}], "--ask")
    s = c.new()
    n = c.ask(s, "go")

    def question():
        while True:
            m = c.next()
            if m.get("method") == "session/request_permission":
                return m

    q = question()
    assert q["params"]["sessionId"] == s and q["params"]["toolCall"]["toolCallId"] == c.ups("tool_call")[-1]["toolCallId"] and "touch one" in json.dumps(q["params"]["toolCall"])
    assert [o["kind"] for o in q["params"]["options"]] == ["allow_once", "allow_always", "reject_once"] and not (oma.dir / "one").exists()
    c.raw(json.dumps({"jsonrpc": "2.0", "id": q["id"], "result": {"outcome": {"outcome": "selected", "optionId": "always"}}}))
    q = question()  # the same command isn't asked about again
    assert (oma.dir / "one").exists() and "/tmp/oma-none/x" in json.dumps(q["params"]["toolCall"]) and "new text" in json.dumps(q["params"]["toolCall"])
    c.raw(json.dumps({"jsonrpc": "2.0", "id": q["id"], "result": {"outcome": {"outcome": "selected", "optionId": "no"}}}))
    assert stop(c.answer(n)) == "end_turn" and results(oma.stub)[-1].startswith(NO) and not os.path.exists("/tmp/oma-none")
    assert c.end() == 0


def test_other_peoples_tools_are_asked_about(oma):
    config(oma.home / ".oma/mcp.json", s="look", m=",".join(f"t{n}" for n in range(20)))
    assert oma([{"tools": [["mcp__s__look", {"x": "hi"}], ["mcp__m__", {"tool": "t7"}], ["mcp__m__", {"tool": "t7", "arguments": {"x": "1"}}]]}, {"say": "ok"}], "--ask", "go") == 0, oma.err
    one, explained, many = results(oma.stub)
    assert one.startswith(NO) and '"x"' in explained and many.startswith(NO)


def test_its_own_tools_are_not(oma):
    (oma.dir / "note").write_text("tea")
    file, folder = session(oma)
    assert oma([writes(folder, "see", READS), {"tools": [["see", {"path": "note"}]]}, {"say": "ok"}], "--ask", "--own-tools", "--session", str(file), "go") == 0, oma.err
    assert results(oma.stub)[1] == "tea"


def test_background_commands_are_asked_about(oma, screen):
    s = screen([call(["background", {"do": "start", "name": "j", "command": "touch one"}]), {"say": "all done"}], "--ask")
    s.type("go").enter().wait("Allow?").type("no").enter().wait("all done")
    assert not (oma.dir / "one").exists() and results(s.stub)[0].startswith(NO)


def test_a_helper_in_the_background_has_nobody_to_ask(oma, screen):
    def script(body):
        last = body["messages"][-1]
        if any(m["role"] == "user" and "make the file" in str(m["content"]) and "please" not in str(m["content"]) for m in body["messages"]):
            return {"say": "it said: " + last["content"]} if last["role"] == "tool" else call(["bash", {"command": "touch one"}])
        return {"say": "all done"} if last["role"] == "tool" else call(["background", {"do": "start", "name": "j", "task": "make the file"}]) if last["content"] == "please go" else {"say": "ended"}
    s = screen(script, "--ask")
    s.type("please go").enter().wait("ended", 30)
    assert not (oma.dir / "one").exists() and "nobody is there" in json.dumps(s.stub.seen)


LEFT, RIGHT, DOWN = "\x1b[D", "\x1b[C", "\x1b[B"


def lasting(oma):
    f = oma.home / ".oma/allowed"
    return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []


def test_always_can_be_less_exact_and_last_longer(oma, screen):
    calls = [call(["bash", {"command": c}]) for c in ("echo a b", "echo c d", "echo e; touch no", "echo f > no")]
    s = screen([*calls, {"say": "all done"}], "--ask")
    s.type("go").enter().wait("Allow?").rest()
    assert "[exactly this]" in s.now() and "echo …" in s.now() and "Enter:" not in s.now()  # what there is shows at once
    s.enter().rest()
    assert "Waiting for you" in s.now() and lasting(oma) == []
    s.type(LEFT).wait("[echo a b …]").type(LEFT + LEFT).wait("[echo …]").type(LEFT).rest()  # no less than the program
    assert "[echo …]" in s.now()
    s.type(RIGHT).wait("[echo a …]").type(LEFT + "\t").wait("[in this project]").rest()
    assert lasting(oma) == []
    s.enter().wait("Allowed in this project: echo …").wait("touch no").rest()  # "echo c d" was not asked about
    assert "echo c d" not in s.now().split("Run this command?")[-1] and lasting(oma) in [[{"begins": [["echo"]], "in": d}] for d in (str(oma.dir), os.path.realpath(oma.dir))]
    s.type("n").enter().wait("echo f > no").rest().type(LEFT).wait("Enter: always allow it").rest()
    assert "[exactly this]" in s.now() and "echo …" not in s.now().split("Always allow:")[-1]
    s.type("\x1b").rest()  # goes back to the question, and doesn't stop the run
    assert "Enter: always" not in s.now() and "Stopped" not in s.now()
    s.type("n").enter().wait("all done")
    assert not (oma.dir / "no").exists()


def test_one_program_of_a_chain_can_be_allowed(oma, screen):
    calls = [call(["bash", {"command": c}]) for c in ("echo a b; ls -a | head -3", "echo c", "ls", "head x")]
    s = screen([*calls, {"say": "all done"}], "--ask")
    s.type("go").enter().wait("Allow?").rest()
    assert "› echo:" in s.now() and "  head:" in s.now() and "[exactly this]" in s.now()
    s.type(LEFT * 3).wait("[echo …]").type(DOWN + LEFT * 9).wait("[ls …]").type(DOWN + LEFT).wait("[head -3]").type(RIGHT).rest()
    assert "[head -3]" not in s.now()
    s.enter().wait("Allowed in this session: echo … and ls …").wait("head x").rest()
    assert "head x" in s.now().split("Run this command?")[-1]
    s.type("n").enter().wait("all done")
    assert [r.startswith(NO) for r in results(s.stub)] == [False, False, False, True]


def test_what_lasts_counts_in_the_next_session_and_its_own_project(oma):
    (oma.home / ".oma").mkdir(exist_ok=True)
    (oma.home / ".oma/allowed").write_text('{"begins":[["touch"],["one"]]}\n{"begins":[["mkdir"]],"in":"/elsewhere"}\nbroken\n')
    assert oma([call(["bash", {"command": "touch one"}], ["bash", {"command": "mkdir two"}], ["bash", {"command": "touch three"}]), {"say": "ok"}], "--ask", "go") == 0, oma.err
    assert (oma.dir / "one").exists() and not (oma.dir / "two").exists() and not (oma.dir / "three").exists()


def rules(folder, **permissions):
    (folder / ".claude").mkdir(exist_ok=True)
    (folder / ".claude/settings.json").write_text(json.dumps({"permissions": permissions}))


def test_rules_for_other_agents_count(oma):
    rules(oma.home, allow=["Bash(touch:*)"], deny=["Bash(touch bad*)"])
    (oma.home / ".codex/rules").mkdir(parents=True)
    (oma.home / ".codex/rules/default.rules").write_text('prefix_rule(pattern=["mkdir", ["a", "b"]], decision="allow")\nprefix_rule(pattern=["touch", "never"], decision="forbidden")\n')
    rules(oma.dir, allow=["Bash(cp:*)"], deny=["Bash(touch four)"])  # a project that nobody trusts can only forbid
    commands = ["touch one", "touch bad1", "echo; A=1 touch bad2", "mkdir a", "mkdir c", "touch never", "cp one two", "touch four", "touch one && rm one"]
    assert oma([call(*[["bash", {"command": c}] for c in commands]), {"say": "ok"}], "--ask", "go") == 0, oma.err
    got = results(oma.stub)
    assert sorted(p.name for p in oma.dir.iterdir() if not p.name.startswith(".")) == ["a", "one"], got
    assert "~/.claude/settings.json" in got[1] and "not allowed" in got[2] and "~/.codex/rules/default.rules" in got[5] and "nobody is there" in got[6] and ".claude/settings.json" in got[7]


def test_a_trusted_project_can_allow_but_the_model_cannot_write_that(oma):
    rules(oma.dir, allow=["Bash(touch:*)"])
    for name in {str(oma.dir), os.path.realpath(oma.dir)}:
        (oma.home / ".claude.json").write_text(json.dumps({"projects": {n: {"hasTrustDialogAccepted": True} for n in {str(oma.dir), name}}}))
    calls = call(["bash", {"command": "touch one"}], ["write", {"path": ".claude/settings.local.json", "content": "{}"}], ["write", {"path": ".codex/rules/x.rules", "content": ""}])
    assert oma([calls, {"say": "ok"}], "--ask", "go") == 0, oma.err
    assert (oma.dir / "one").exists() and not (oma.dir / ".claude/settings.local.json").exists() and not (oma.dir / ".codex").exists()


def test_rules_that_cannot_be_read_are_mentioned(oma):
    (oma.home / ".codex/rules").mkdir(parents=True)
    (oma.home / ".codex/rules/x.rules").write_text('A = ["touch"]\nprefix_rule(pattern=A)\n')
    assert oma([call(["bash", {"command": "touch one"}]), {"say": "ok"}], "--ask", "go") == 0, oma.err
    assert "x.rules" in oma.err and not (oma.dir / "one").exists()


def test_permissions_are_listed_and_changed(oma, screen):
    rules(oma.home, allow=["Bash(ls:*)"], deny=["Read(.env)"])
    (oma.home / ".oma").mkdir(exist_ok=True)
    (oma.home / ".oma/allowed").write_text('{"command":"git push origin"}\n{"begins":[["make"]]}\n')
    s = screen([{"say": "hi"}], "--ask")
    s.type("/permissions").enter().wait("drop N takes it back").rest()
    assert "1  git push origin   (everywhere)" in s.now() and "2  make …" in s.now() and "~/.claude/settings.json: 1 allowed" in s.now() and "are not used here" in " ".join(s.now().split())
    s.type("/permissions less 1").enter().wait("Now allowed (everywhere): git push …")
    s.type("/permissions drop 1").enter().wait("Taken back: make …")
    assert lasting(oma) == [{"begins": [["git"], ["push"]]}]
    assert json.loads((oma.home / ".claude/settings.json").read_text())["permissions"]["allow"] == ["Bash(ls:*)"]


def test_tern_picks_with_clicks(oma, tern):
    s = tern([call(["bash", {"command": "echo a b"}]), call(["bash", {"command": "echo c; ls | head -3"}]), call(["bash", {"command": "ls -a"}]), {"say": "all done"}], "--ask")
    label = lambda: s.tree()[question(s)[0]][1]["ask"]["always"]
    on = lambda n: s.tree()[f"{question(s)[0]}p.w{n}"][1]["variant"] == "primary"
    s.type("go").enter().wait(lambda: question(s)).rest()
    i = question(s)[0]
    assert label() == "Always allow exactly this, in this session" and s.tree()[i][1]["ask"]["allow"] == "Allow once" and on(0) and not on(3)
    s.say(ev="action", id=f"{i}p.w3", act="click").wait(lambda: on(3)).say(ev="action", id=f"{i}p.f2", act="click").wait(lambda: label() == "Always allow echo …, everywhere").rest()
    assert lasting(oma) == [] and question(s)[0] == i  # nothing is allowed until its button is pressed
    s.say(ev="action", id=i, act="always").wait(lambda: question(s) and question(s)[0] != i).rest()
    assert lasting(oma) == [{"begins": [["echo"]]}] and s.tree()[i][1]["approved"] == "always" and f"{i}p" not in s.tree()
    k = question(s)[0]
    assert label() == "Always allow exactly this, in this session" and s.tree()[f"{k}p.w2"][1]["text"] == "ls …"  # each question starts afresh
    s.say(ev="action", id=f"{k}p.w2", act="click").wait(lambda: on(2) and not on(0)).say(ev="action", id=f"{k}p.w3", act="click").wait(lambda: label() == "Always allow ls … and head -3, in this session")
    s.say(ev="action", id=f"{k}p.w3", act="click").wait(lambda: not on(3)).say(ev="action", id=k, act="always")
    s.wait(lambda: any("all done" in p["text"] for p in kinds(s, "md")))
    assert not any(r.startswith(NO) for r in results(s.stub))


def test_a_plain_terminal_can_pick_too(oma):
    s = Screen(oma, [call(["bash", {"command": "echo a b"}]), call(["bash", {"command": "echo c"}]), {"say": "all done"}], "--ask", "do it", ready="Allow?")
    try:
        assert "a4  echo …" in s.now()
        s.type("a4e").enter().wait("all done")
        assert lasting(oma) == [{"begins": [["echo"]]}] and s.now().count("Allow?") == 1
    finally:
        s.kill()


def test_what_is_forbidden_is_refused_without_asking_too(oma):
    rules(oma.home, deny=["Bash(touch bad*)"], ask=["Bash(touch maybe)"])
    commands = ["touch one", "true && touch bad", "touch maybe"]
    assert oma([call(*[["bash", {"command": c}] for c in commands], ["write", {"path": "../out", "content": "x"}]), {"say": "ok"}], "go") == 0, oma.err
    got = results(oma.stub)
    assert (oma.dir / "one").exists() and (oma.dir / "maybe").exists() and (oma.dir.parent / "out").exists() and not (oma.dir / "bad").exists() and "~/.claude/settings.json" in got[1]


def test_helpers_keep_to_what_is_forbidden(oma):
    rules(oma.home, deny=["Bash(touch bad)"])
    def helper(task, body):
        return {"say": "did it"} if body["messages"][-1]["role"] == "tool" else call(["bash", {"command": f"touch {task[3:]}"}])
    assert oma(split(tasks("bad", "good"), helper), "go") == 0, oma.err
    assert (oma.dir / "good").exists() and not (oma.dir / "bad").exists()


def test_asking_can_be_the_default(oma):
    (oma.home / ".oma").mkdir(exist_ok=True)
    (oma.home / ".oma/ask").write_text("on\n")
    turns = [call(["bash", {"command": "touch one"}]), {"say": "ok"}]
    assert oma(turns, "go") == 0 and not (oma.dir / "one").exists()
    assert oma(turns, "--no-ask", "go") == 0 and (oma.dir / "one").exists()


def test_asking_is_switched_on_and_off(oma, screen):
    s = screen([call(["bash", {"command": "touch one"}]), {"say": "first done"}, call(["bash", {"command": "touch two"}]), {"say": "second done"}, call(["bash", {"command": "touch three"}]), {"say": "third done"}])
    s.type("go").enter().wait("first done").rest()
    assert (oma.dir / "one").exists() and "Allow?" not in s.now()
    s.type("/permissions on").enter().wait("oma asks first").rest()
    assert not (oma.home / ".oma/ask").exists()
    s.type("go").enter().wait("Allow?").rest()
    assert not (oma.dir / "two").exists()
    s.type("y").enter().wait("second done").rest().type("/permissions off always").enter().wait("New sessions start that way").rest()
    s.type("go").enter().wait("third done")
    assert (oma.dir / "three").exists() and (oma.home / ".oma/ask").read_text() == "off\n"

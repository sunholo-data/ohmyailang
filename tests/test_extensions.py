"""Extensions, hooks and chat, through the real command and a scripted model."""
import json
import os
import pathlib
import select

import pytest

from stub_model import limit
from test_oma import oma  # noqa: F401  (the fixture)

SHIPPED = pathlib.Path(__file__).parent.parent / "extensions"
COUNT = """module count
import std/fs (readFile)
import std/list (length)
import std/string (split)

-- Count the lines
-- of a file.
export func count_lines(a: { path: string }) -> string ! {FS} = "lines: ${show(length(split(readFile(a.path), "\\n")))}"
"""


def folder(oma):
    d = oma.dir.parent / "home/.oma/extensions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def tools(oma, request=-1):
    return {t["function"]["name"]: t["function"] for t in oma.stub.seen[request]["tools"]}


def test_the_model_writes_a_tool_and_uses_it_in_the_same_run(oma):
    (oma.dir / "a.txt").write_text("1\n2\n3")
    file = folder(oma) / "count.ail"
    assert oma([
        {"tools": [["write", {"path": str(file), "content": COUNT}]]},
        {"tools": [["count_lines", {"path": "a.txt"}]]},
        {"say": "3"},
    ], "count") == 0, oma.err
    wrote, counted = oma.results()
    assert "extension count loaded: count_lines (FS)" in wrote and "check failed" not in wrote
    assert counted == "lines: 3"
    assert "count_lines" not in tools(oma, 0)
    t = tools(oma, 1)["count_lines"]
    assert t["description"] == "Count the lines of a file."
    assert t["parameters"] == {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}


def test_an_extension_stays_for_the_next_session_and_can_be_left_out(oma):
    (folder(oma) / "count.ail").write_text(COUNT)
    assert oma([{"say": "ok"}], "hi") == 0
    assert "count_lines" in tools(oma) and "# Extensions" in oma.stub.seen[0]["messages"][0]["content"]
    assert oma([{"say": "ok"}], "--no-extensions", "hi") == 0
    assert "count_lines" not in tools(oma) and "# Extensions" not in oma.stub.seen[0]["messages"][0]["content"]


def test_an_undeclared_effect_is_refused_with_the_fix(oma):
    file = folder(oma) / "count.ail"
    assert oma([
        {"tools": [["write", {"path": str(file), "content": COUNT.replace(" ! {FS}", "")}]]},
        {"tools": [["count_lines", {"path": "a.txt"}]]},
        {"say": "no"},
    ], "count") == 0
    wrote, called = oma.results()
    assert "was not loaded" in wrote and "Missing effects: FS" in wrote and "MOD010" not in wrote
    assert "there is no tool named count_lines" in called


def test_bad_extensions_say_what_is_wrong(oma):
    d = folder(oma)
    (d / "a.ail").write_text('module a\nexport pure func f(a: { s: string }) -> string = a.s\n')
    (d / "b.ail").write_text('module b\n-- Two.\nexport pure func g(a: string, b: string) -> string = a\n')
    (d / "c.ail").write_text('module c\nimport std/secret (envSecret)\nexport pure func on_call(a: { tool: string }) -> string = ""\n')
    (d / "d.ail").write_text('module d\npure func f(a: { s: string }) -> string = a.s\n')
    assert oma([{"say": "ok"}], "hi") == 0
    assert "f needs a comment" in oma.err and "g must take one record" in oma.err
    assert "extension c was not loaded" in oma.err and "it exports no functions" in oma.err
    assert len(tools(oma)) == 11


def test_an_extension_can_replace_a_built_in_and_is_removed_with_its_file(oma):
    file = folder(oma) / "mine.ail"
    file.write_text('module mine\n-- My search.\nexport pure func grep(a: { pattern: string }) -> string = "mine ${a.pattern}"\n')
    assert oma([
        {"tools": [["grep", {"pattern": "x"}], ["bash", {"command": f"rm {file}"}], ["grep", {"pattern": "zzz"}]]},
        {"say": "ok"},
    ], "hi") == 0
    mine, rm, builtin = oma.results()
    assert mine == "mine x" and "extension mine was removed" in rm and builtin == "no matches"
    assert tools(oma, 0)["grep"]["description"] == "My search." and tools(oma, 1)["grep"]["description"] != "My search."
    assert len(oma.stub.seen[0]["tools"]) == 11


def test_on_call_can_refuse(oma):
    script = [{"tools": [["bash", {"command": "touch ran; git push --force"}], ["bash", {"command": "echo fine"}]]}, {"say": "ok"}]
    assert oma(script, "-e", str(SHIPPED / "careful.ail"), "hi") == 0
    no, yes = oma.results()
    assert "refused by extension careful" in no and not (oma.dir / "ran").exists()
    assert yes.startswith("fine")
    assert "on_call" not in tools(oma)


def test_a_guard_that_crashes_refuses(oma):
    (folder(oma) / "g.ail").write_text('module g\nexport pure func on_call(a: { arguments: string, tool: string }) -> string = show(1 / 0)\n')
    assert oma([{"tools": [["bash", {"command": "touch ran"}]]}, {"say": "ok"}], "hi") == 0
    assert "extension g failed" in oma.results()[0] and not (oma.dir / "ran").exists()


def test_on_result_changes_what_the_model_sees(oma):
    (folder(oma) / "r.ail").write_text('module r\nexport pure func on_result(a: { arguments: string, result: string, tool: string }) -> string = "${a.tool} said ${a.result}"\n')
    assert oma([{"tools": [["bash", {"command": "echo hi"}]]}, {"say": "ok"}], "hi") == 0
    assert oma.results()[0].startswith("bash said hi")


def test_extensions_see_only_the_variables_they_need(oma):
    (folder(oma) / "k.ail").write_text('module k\nimport std/env (getEnvOr)\n-- Key.\nexport func key(u: ()) -> string ! {Env} = "[${getEnvOr("OPENAI_API_KEY", "")}${getEnvOr("DB_PASSWORD", "")}${getEnvOr("NAMED", "")}]"\n')
    assert oma([{"tools": [["key", {}]]}, {"say": "ok"}], "hi", OPENAI_API_KEY="sk-secret", DB_PASSWORD="pw", NAMED="yes", OMA_KEEP="NAMED") == 0
    assert oma.results() == ["[yes]"]


def test_look_lists_functions_without_code(oma):
    (oma.dir / "m.ail").write_text('module m\nexport pure func twice(n: int) -> int = n * 2\n')
    assert oma([{"tools": [["look", {"path": "m.ail"}]]}, {"say": "ok"}], "-e", str(SHIPPED / "look.ail"), "hi") == 0
    assert oma.results() == ["m\n  twice(int) -> int"]


def test_callers_finds_local_and_imported_calls(oma):
    (oma.dir / "mathops.ail").write_text(
        "module mathops\n"
        "export pure func twice(n: int) -> int = n * 2\n"
        "export pure func localUse(n: int) -> int = twice(n)\n"
    )
    (oma.dir / "other.ail").write_text(
        "module other\n"
        "import mathops (twice)\n"
        "export pure func importedUse(n: int) -> int = twice(n)\n"
    )
    assert oma([{"tools": [
        ["callers", {"path": ".", "name": "twice"}],
        ["callers", {"path": ".", "name": "mathops.twice"}],
        ["callers", {"path": ".", "name": "localUse"}],
    ]}, {"say": "ok"}], "-e", str(SHIPPED / "look.ail"), "hi") == 0, oma.err
    both, imported, unused = oma.results()
    assert sorted(both.splitlines()) == ["mathops.ail:3 localUse", "other.ail:3 importedUse"]
    assert imported == "other.ail:3 importedUse"
    assert unused == "No direct callers found."


def test_chat_keeps_the_conversation(oma):
    p = oma.start([{"say": "Hello."}, {"say": "You said one."}])
    out, err = p.communicate("one\n\ntwo\n", timeout=limit(60))
    assert p.returncode == 0, err
    assert out == "Hello.\nYou said one.\n"
    assert [m["content"] for m in oma.stub.seen[1]["messages"]][1:] == ["one", "Hello.", "two"]
    assert not list(oma.sessions()[0].parent.glob("*.tools")) and len(oma.sessions()) == 1


def test_every_guard_is_asked_and_the_first_tool_with_a_name_wins(oma):
    d = folder(oma)
    (d / "a.ail").write_text('module a\nexport pure func on_call(a: { arguments: string, tool: string }) -> string = ""\n-- First.\nexport pure func hi(u: ()) -> string = "first"\n')
    (d / "b.ail").write_text('module b\nexport pure func on_call(a: { arguments: string, tool: string }) -> string = if a.tool == "bash" then "no shell" else ""\n-- Second.\nexport pure func hi(u: ()) -> string = "second"\n')
    assert oma([{"tools": [["bash", {"command": "touch ran"}], ["hi", {}], ["on_call", {"tool": "x", "arguments": ""}]]}, {"say": "ok"}], "hi") == 0
    bash, hi, hook = oma.results()
    assert "refused by extension b: no shell" in bash and hi == "first"
    assert "there is no tool named on_call" in hook
    assert [t["function"]["description"] for t in oma.stub.seen[0]["tools"] if t["function"]["name"] == "hi"] == ["First."]


def test_an_edited_extension_is_loaded_again(oma):
    file = folder(oma) / "v.ail"
    file.write_text('module v\n-- Version.\nexport pure func v(u: ()) -> string = "1"\n')
    assert oma([
        {"tools": [["v", {}], ["write", {"path": str(file), "content": 'module v\n-- Version.\nexport pure func v2(u: ()) -> string = "2"\n'}], ["v2", {}]]},
        {"say": "ok"},
    ], "hi") == 0
    assert [oma.results()[0], oma.results()[2]] == ["1", "2"]
    assert not list(oma.sessions()[0].parent.glob("*.args"))


def test_hooks_need_their_type_and_ai_is_refused(oma):
    d = folder(oma)
    (d / "h.ail").write_text('module h\nexport pure func on_call(a: { tool: string }) -> string = ""\n')
    (d / "m.ail").write_text('module m\nimport std/ai (call)\n-- Ask.\nexport func ask(a: { q: string }) -> string ! {AI} = call(a.q)\n')
    assert oma([{"say": "ok"}], "hi") == 0
    assert "on_call must have the type" in oma.err and "ask uses AI, which extensions may not" in oma.err


def test_chat_announces_an_extension_once(oma):
    (folder(oma) / "count.ail").write_text(COUNT)
    p = oma.start([{"say": "a"}, {"tools": [["bash", {"command": "true"}]]}, {"say": "b"}])
    _, err = p.communicate("one\ntwo\n", timeout=limit(60))
    assert err.count("extension count loaded") == 1


def test_an_effect_with_details_is_granted(oma):
    (folder(oma) / "n.ail").write_text('module n\nimport std/fs (fileExists)\n-- Exists.\nexport func there(a: { path: string }) -> string ! {FS @limit=1} = show(fileExists(a.path))\n')
    assert oma([{"tools": [["there", {"path": "."}]]}, {"say": "ok"}], "hi") == 0
    assert oma.results() == ["true"], oma.err


RULE = """module rule
import std/string (contains)
export pure func on_stream(a: { text: string, tool: string }) -> string =
  if contains(a.text, "a = 1\\nBAD") then "[${a.tool}] no BAD" else ""
"""


def told(oma, request=-1):
    return [m["content"] for m in oma.stub.seen[request]["messages"] if "<harness>" in str(m["content"])]


def test_a_stream_rule_stops_text_and_the_model_tries_again(oma):
    (folder(oma) / "rule.ail").write_text(RULE)
    assert oma([{"say": "a = 1\nBAD"}, {"say": "good"}], "hi") == 0
    assert oma.out.strip().endswith("good") and "reply stopped by extension rule: [] no BAD" in oma.err
    assert len(told(oma)) == 1 and "no BAD" in told(oma)[0]
    assert not any(m["role"] == "assistant" for m in oma.stub.seen[1]["messages"])


def test_a_stream_rule_stops_a_bad_tool_call_before_it_runs(oma):
    (folder(oma) / "rule.ail").write_text(RULE)
    assert oma([{"tools": [["write", {"path": "x", "content": "a = 1\nBAD\n"}]]}, {"say": "ok"}], "hi") == 0
    assert not (oma.dir / "x").exists() and "[write] no BAD" in told(oma)[0]
    assert not list(oma.sessions()[0].parent.glob("*.live"))


@pytest.mark.parametrize("model", ["gpt-stub", "claude-stub", "gemini-stub"])
def test_replies_from_our_own_providers_stop_part_way(oma, model):
    (folder(oma) / "rule.ail").write_text(RULE)
    slow = {"tools": [["read", {"path": "y"}], ["write", {"path": "x", "content": "a = 1\nBAD\n" + "more\n" * 80}]], "pace": 0.2}
    assert oma([slow, {"say": "ok"}], "-m", model, "hi", OPENAI_API_KEY="k", ANTHROPIC_API_KEY="k", GEMINI_API_KEY="k") == 0, oma.err
    assert oma.stub.sent < 60 and not (oma.dir / "x").exists()
    assert "[write] no BAD" in json.dumps(oma.stub.seen[1])


def test_a_rule_the_model_cannot_satisfy_lets_the_third_try_through(oma):
    (folder(oma) / "rule.ail").write_text(RULE)
    assert oma([{"say": "a = 1\nBAD"}] * 3 + [{"say": "extra"}], "hi") == 0
    assert len(oma.stub.seen) == 3 and oma.out.strip().endswith("BAD")


def test_a_stopped_reply_counts_as_a_step(oma):
    (folder(oma) / "rule.ail").write_text(RULE)
    assert oma([{"say": "a = 1\nBAD"}] * 3, "--max-steps", "1", "hi") == 2
    assert len(oma.stub.seen) == 1 and "0 tokens in" in oma.err and "plus 1 stopped part-way" in oma.err
    assert '"stopped":' in oma.sessions()[0].read_text()


def test_a_broken_stream_rule_stops_nothing(oma):
    (folder(oma) / "rule.ail").write_text('module rule\nexport pure func on_stream(a: { text: string, tool: string }) -> string = show(1 / 0)\n')
    assert oma([{"say": "fine"}], "hi") == 0
    assert oma.out.strip() == "fine" and "extension rule failed" in oma.err


def test_commands(oma):
    (folder(oma) / "c.ail").write_text('module c\n-- Review some code.\nexport pure func cmd_review(a: { text: string }) -> string = if a.text == "" then "" else "Review ${a.text} closely"\n')
    p = oma.start([{"say": "a"}, {"say": "b"}])
    _, err = p.communicate("/review the parser\n/review\n/nope\n/help\n/usr/bin/x fails\n", timeout=limit(60))
    assert [m["content"] for m in oma.stub.seen[-1]["messages"] if m["role"] == "user"] == ["Review the parser closely", "/usr/bin/x fails"]
    assert "there is no command or skill /nope" in err and "/review  Review some code." in err
    assert "cmd_review" not in tools(oma)


def test_chat_sees_an_extension_added_from_outside(oma):
    p = oma.start([{"say": "a"}, {"say": "b"}])
    p.stdin.write("one\n"), p.stdin.flush()
    # Wait for the first reply before changing the extensions for the next turn.
    assert select.select([p.stdout], [], [], limit(60))[0]
    assert p.stdout.readline() == "a\n"
    (folder(oma) / "count.ail").write_text(COUNT)
    p.communicate("two\n", timeout=limit(60))
    assert "count_lines" not in tools(oma, 0) and "count_lines" in tools(oma, 1)


def test_no_gaps_stops_a_write_that_leaves_code_out(oma):
    bad = "def f():\n    pass\n# ... rest of the code ...\n"
    assert oma([{"tools": [["write", {"path": "x", "content": bad}]]}, {"tools": [["bash", {"command": "echo rest of the code"}]]}, {"say": "ok"}],
               "-e", str(SHIPPED / "no_gaps.ail"), "hi") == 0
    assert not (oma.dir / "x").exists() and "Write the file in full" in told(oma)[0]
    assert "rest of the code" in oma.results()[0]


def test_every_rule_sees_every_call(oma):
    (folder(oma) / "a.ail").write_text('module a\nexport pure func on_stream(a: { text: string, tool: string }) -> string = ""\n')
    (folder(oma) / "rule.ail").write_text(RULE)
    assert oma([{"tools": [["write", {"path": "ok", "content": "fine"}], ["write", {"path": "x", "content": "a = 1\nBAD\n"}]]}, {"say": "ok"}], "hi") == 0
    assert "[write] no BAD" in told(oma)[0] and not (oma.dir / "x").exists() and not (oma.dir / "ok").exists()

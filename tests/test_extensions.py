"""Extensions, hooks and chat, through the real command and a scripted model."""
import os
import pathlib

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
    assert len(tools(oma)) == 6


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
    assert len(oma.stub.seen[0]["tools"]) == 6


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


def test_extensions_do_not_see_model_keys(oma):
    (folder(oma) / "k.ail").write_text('module k\nimport std/env (getEnvOr)\n-- Key.\nexport func key(u: ()) -> string ! {Env} = "[${getEnvOr("OPENAI_API_KEY", "")}]"\n')
    assert oma([{"tools": [["key", {}]]}, {"say": "ok"}], "hi", OPENAI_API_KEY="sk-secret") == 0
    assert oma.results() == ["[]"]


def test_look_lists_functions_without_code(oma):
    (oma.dir / "m.ail").write_text('module m\nexport pure func twice(n: int) -> int = n * 2\n')
    assert oma([{"tools": [["look", {"path": "m.ail"}]]}, {"say": "ok"}], "-e", str(SHIPPED / "look.ail"), "hi") == 0
    assert oma.results() == ["m\n  twice(int) -> int"]


def test_chat_keeps_the_conversation(oma):
    p = oma.start([{"say": "Hello."}, {"say": "You said one."}])
    out, err = p.communicate("one\n\ntwo\n", timeout=60)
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
    _, err = p.communicate("one\ntwo\n", timeout=60)
    assert err.count("extension count loaded") == 1


def test_an_effect_with_details_is_granted(oma):
    (folder(oma) / "n.ail").write_text('module n\nimport std/fs (fileExists)\n-- Exists.\nexport func there(a: { path: string }) -> string ! {FS @limit=1} = show(fileExists(a.path))\n')
    assert oma([{"tools": [["there", {"path": "."}]]}, {"say": "ok"}], "hi") == 0
    assert oma.results() == ["true"], oma.err

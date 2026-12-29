"""A summary standing in for the older part of a conversation, through the real command."""
import json

import pytest

from test_compact import LIMIT, big, left_out, read
from test_extensions import folder, tools
from test_oma import oma  # noqa: F401  (the fixture)

SUMMARY = "Goal: change x. Done: wrote w1, w2 and w3, each checked by reading it back. The secret number is 4711. Next: finish."
ASK, CUT, GO_ON = "Write a handoff for yourself", "To save room, your earlier replies", "Go on with the task"


def write(n, **more):
    return {"tools": [["write", {"path": f"w{n}", "content": f"text{n} " * 900}]], **more}


def texts(oma, request=-1):
    return [m["content"] or "" for m in oma.stub.seen[request]["messages"]]


def paired(oma):
    """Every request answers every call it holds, and nothing else."""
    for r in oma.stub.seen:
        ms = r["messages"]
        assert [c["id"] for m in ms for c in m.get("tool_calls") or []] == [m["tool_call_id"] for m in ms if m["role"] == "tool"]


def test_a_summary_stands_in_for_the_older_part(oma):
    assert oma([write(1), write(2), write(3, **{"in": 4100}), {"say": SUMMARY, "in": 6000}, read("w1"), {"say": "done"}], *LIMIT, "please change x") == 0, oma.err
    assert [ASK in json.dumps(r) for r in oma.stub.seen] == [False] * 3 + [True] * 3
    assert "text1" in json.dumps(oma.stub.seen[3])
    after = texts(oma, 4)
    assert after[1] == "please change x" and CUT in after[2] and SUMMARY in after and GO_ON in after[-2] and "Counted by the harness" in after[-1]
    assert "text1 text1" not in json.dumps(oma.stub.seen[4]) and "summary further down" in after[2]
    assert after.index(SUMMARY) > 2 and "recall" in tools(oma, 4)
    assert oma.out.strip().endswith("done") and "a summary now stands in" in oma.err
    assert "text1 text1" in oma.sessions()[0].read_text()
    paired(oma)


def test_the_last_steps_stay_word_for_word(oma):
    small = {"tools": [["bash", {"command": "echo recent"}]]}
    assert oma([write(1), write(2), write(3), small, {**small, "in": 4100}, {"say": SUMMARY, "in": 4200}, {"say": "done"}], *LIMIT, "go") == 0
    last = json.dumps(oma.stub.seen[-1])
    assert last.count("recent\\n") >= 2 and "text3 text3" not in last
    paired(oma)


def test_every_message_from_the_person_stays_and_a_resume_sends_the_same(oma):
    assert oma([write(1), {"say": "one done"}], *LIMIT, "FIRST wish") == 0
    assert oma([write(2, **{"in": 4100}), {"say": SUMMARY, "in": 4200}, {"say": "two done"}], *LIMIT, "--resume", "SECOND wish") == 0
    sent = texts(oma)
    assert sent[1:3] == ["FIRST wish", "SECOND wish"] and CUT in sent[3] and "one done" not in sent
    assert oma([{"say": "ok"}], *LIMIT, "--resume", "THIRD wish") == 0
    assert texts(oma)[:len(sent)] == sent and texts(oma)[-1] == "THIRD wish"
    paired(oma)


def test_a_second_handoff_replaces_the_first(oma):
    second = SUMMARY.replace("4711", "4711 and 12")
    assert oma([write(1), write(2, **{"in": 4100}), {"say": SUMMARY, "in": 4200}, write(3), write(4, **{"in": 4100}), {"say": second, "in": 4200}, {"say": "done"}], *LIMIT, "go") == 0
    assert SUMMARY in texts(oma, 5) and SUMMARY not in texts(oma) and second in texts(oma)
    assert sum(CUT in t for t in texts(oma)) == 1
    assert sum(ASK in t for t in texts(oma)) == 1 and sum(GO_ON in t for t in texts(oma)) == 1  # the harness's own old messages go too
    paired(oma)


def test_tool_results_go_first_when_that_is_enough(oma):
    big(oma, "a", "b")
    assert oma([read("a"), read("b", **{"in": 2200}), {"say": "NOTES", "in": 4200}, {"say": "ok"}], *LIMIT, "go") == 0
    assert ASK not in json.dumps(oma.stub.seen) and left_out(oma.results())[0]


def test_an_empty_summary_drops_nothing(oma):
    assert oma([write(1), write(2, **{"in": 4100})] + [{"say": "ok", "in": 4200}] * 9, *LIMIT, "go") == 0
    assert "asked once more" in oma.err and len(oma.stub.seen) <= 6
    assert sum(ASK in t for t in texts(oma)) == 2
    assert "text1 text1" in json.dumps(oma.stub.seen[-1]) and CUT not in json.dumps(oma.stub.seen[-1])


def test_a_summary_may_come_with_tool_calls(oma):
    assert oma([write(1), write(2, **{"in": 4100}), {"say": SUMMARY, "tools": [["bash", {"command": "echo more"}]], "in": 4200}, {"say": "done"}], *LIMIT, "go") == 0
    assert GO_ON not in json.dumps(oma.stub.seen[-1]) and SUMMARY in texts(oma) and "more\n" in oma.results()[-1]
    paired(oma)


@pytest.mark.parametrize("model", ["ollama:stub", "gpt-6-luna", "claude-haiku-5-5", "gemini-3.5-flash-lite"])
def test_a_refusal_with_only_messages_left_is_recovered(oma, model):
    assert oma([write(1), write(2), write(3), {"status": 400, "why": "prompt is too long, over the context window"}, {"say": "done"}], "-m", model, "go", OPENAI_API_KEY="k", ANTHROPIC_API_KEY="k", GEMINI_API_KEY="k") == 0, oma.err
    last = json.dumps(oma.stub.seen[-1])
    assert "There was no room to write a summary" in last and "text1 text1" not in last
    assert "no room to write a summary first" in oma.err and "The recall tool" in last and '"name": "recall"' in last
    if model == "gpt-6-luna":
        items = oma.stub.seen[-1]["input"]
        calls = [i["call_id"] for i in items if i["type"] == "function_call"]
        assert calls == [i["call_id"] for i in items if i["type"] == "function_call_output"]
        assert "secret-0" not in last
    elif model == "claude-haiku-5-5":
        blocks = [b for m in oma.stub.seen[-1]["messages"] for b in m["content"]]
        assert [b["id"] for b in blocks if b["type"] == "tool_use"] == [b["tool_use_id"] for b in blocks if b["type"] == "tool_result"]
        assert "secret-0" not in last
    elif model == "gemini-3.5-flash-lite":
        steps = oma.stub.seen[-1]["input"]
        assert [s["id"] for s in steps if s["type"] == "function_call"] == [s["call_id"] for s in steps if s["type"] == "function_result"]
        assert all(s["name"] for s in steps if s["type"] == "function_result") and "secret-0" not in last
    else:
        paired(oma)


def test_a_refusal_keeps_the_last_summary(oma):
    assert oma([write(1), write(2, **{"in": 4100}), {"say": SUMMARY, "in": 4200}, write(3), write(4), {"status": 400, "why": "prompt is too long"}, {"say": "done"}], *LIMIT, "go") == 0, oma.err
    assert any(CUT in t and "4711" in t for t in texts(oma)) and "the last one stays" in oma.err
    paired(oma)


def test_repeated_refusals_end(oma):
    assert oma([write(1), write(2)] + [{"status": 400, "why": "prompt is too long"}] * 20, "go") == 1
    assert len(oma.stub.seen) < 8 and "nothing more can be left out" in oma.err


def hook(oma, body, effects="", imports=""):
    (folder(oma) / "h.ail").write_text(f"module h\n{imports}export func on_handoff(a: {{ messages: string, target: int, tokens: int }}) -> string{effects} = {body}\n")


def test_an_extension_writes_the_summary(oma):
    log = oma.dir.parent / "log"
    hook(oma, f'{{\n  writeFile("{log}", a.messages)\n  "MY OWN SUMMARY"\n}}', " ! {FS}", "import std/fs (writeFile)\n")
    script = [write(1), write(2, **{"in": 4100}), write(3), write(4, **{"in": 4100}), {"say": "done"}]
    assert oma(script, *LIMIT, "a wish") == 0, oma.err
    assert ASK not in json.dumps(oma.stub.seen) and len(oma.stub.seen) == 5
    assert "MY OWN SUMMARY" in texts(oma)[2] and "text1 text1" not in json.dumps(oma.stub.seen[-1])
    rows = [json.loads(x) for x in log.read_text().splitlines()]
    assert rows[0] == {"role": "summary", "content": "MY OWN SUMMARY", "calls": []}
    assert "text1" not in log.read_text() and any(c["tool"] == "write" and "text2" in c["arguments"] or "text3" in c["arguments"] for r in rows for c in r["calls"])
    paired(oma)


@pytest.mark.parametrize("body,want,said", [
    ('"ask: Sum up in French."', "Sum up in French.", ""),
    ('""', ASK, ""),
    ("show(1 / (a.target - a.target))", ASK, "extension h failed"),
])
def test_an_extension_can_change_what_is_asked(oma, body, want, said):
    hook(oma, body)
    assert oma([write(1), write(2, **{"in": 4100}), {"say": SUMMARY, "in": 4200}, {"say": "done"}], *LIMIT, "go") == 0
    assert want in texts(oma, 2)[-1] and SUMMARY in texts(oma) and said in oma.err


def test_recall_still_finds_results_from_before_the_cut(oma):
    (oma.dir / "a").write_text("early fact 99\n")
    assert oma([read("a"), write(1), write(2, **{"in": 4100}), {"say": SUMMARY, "in": 4200}, {"tools": [["recall", {"n": 1}]]}, {"say": "done"}], *LIMIT, "go") == 0
    assert "early fact 99" in oma.results()[-1] and "early fact" not in json.dumps(oma.stub.seen[4])


def test_a_model_that_writes_no_summary_is_not_asked_again_later(oma):
    big(oma, "a", "b")
    script = [write(1), write(2), read("a", **{"in": 5800}), {**read("b"), "in": 5900}, {**read("a"), "in": 6000}, write(3, **{"in": 6000}), write(4, **{"in": 6000}), {"say": "done"}]
    assert oma(script, *LIMIT, "go") == 0, oma.err
    assert "left out" in oma.err and sum(ASK in t for t in texts(oma)) == 2
    paired(oma)


def test_results_left_out_after_a_cut_are_the_right_ones(oma):
    big(oma, "a", "b")
    script = [write(1), write(2, **{"in": 4100}), {"say": SUMMARY, "in": 4200}, read("a"), read("b", **{"in": 2200}), {"say": "NOTES", "in": 4200}, {"say": "done"}]
    assert oma(script, *LIMIT, "go") == 0, oma.err
    assert SUMMARY in texts(oma) and "NOTES" in texts(oma)
    assert left_out(oma.results())[-2:] == [True, True] and "text1 text1" not in json.dumps(oma.stub.seen[-1])
    paired(oma)


def test_how_to_make_tools_is_told_again_after_a_summary(oma):
    script = [write(1), write(2), write(3, **{"in": 4100}), {"say": SUMMARY, "in": 6000}, read("w1"), {"say": "done"}]
    assert oma(script, *LIMIT, "--own-tools", "please change x") == 0, oma.err
    guides = [json.dumps(r["messages"]).count("# Your own tools") for r in oma.stub.seen]
    assert CUT in json.dumps(oma.stub.seen[4]) and guides == [1] * 6, guides
    paired(oma)

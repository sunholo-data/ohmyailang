"""`oma --agui`, through the real command and a scripted model."""
import json

from test_mcp import CARD, config
from test_oma import oma  # noqa: F401  (the fixture)
from stub_model import limit


def request(text="hi", thread="t/../1", run="r1", **more):
    return {"threadId": thread, "runId": run, "messages": [{"id": "m1", "role": "user", "content": text}], **more}


def web(oma, script, body, *args, **env):
    p = oma.start(script, "--agui", *args, **env)
    oma.out, oma.err = p.communicate(json.dumps(body, indent=1) if isinstance(body, dict) else body, timeout=limit(60))
    frames = oma.out.split("\n\n")
    assert frames.pop() == "" and all(f.startswith("data: ") and "\n" not in f for f in frames)
    oma.code = p.returncode
    return [json.loads(f[6:]) for f in frames]


def kinds(events):
    return [e["type"] for e in events]


def asked(oma, request=-1):
    return [m["content"] for m in oma.stub.seen[request]["messages"] if m["role"] == "user"]


def test_a_run_is_an_event_stream(oma):
    (oma.dir / "a.txt").write_text("inside\n")
    es = web(oma, [{"say": "Looking.", "tools": [["read", {"path": "a.txt"}]]}, {"say": "It says inside."}], request())
    assert oma.code == 0, oma.err
    assert [k for i, k in enumerate(kinds(es)) if i == 0 or k != kinds(es)[i - 1]] == [
        "RUN_STARTED", "TEXT_MESSAGE_START", "TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_END", "TOOL_CALL_START", "TOOL_CALL_ARGS", "TOOL_CALL_END",
        "TOOL_CALL_RESULT", "TEXT_MESSAGE_START", "TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_END", "RUN_FINISHED"]
    texts = {}
    for e in es:
        if e["type"] == "TEXT_MESSAGE_CONTENT":
            texts[e["messageId"]] = texts.get(e["messageId"], "") + e["delta"]
    assert [t.strip() for t in texts.values()] == ["Looking.", "It says inside."]
    start, args, result = (next(e for e in es if e["type"] == "TOOL_CALL_" + k) for k in ("START", "ARGS", "RESULT"))
    assert start["toolCallName"] == "read" and json.loads(args["delta"]) == {"path": "a.txt"} and "inside" in result["content"]
    assert start["toolCallId"] == args["toolCallId"] == result["toolCallId"]
    assert es[-1]["outcome"] == {"type": "success"} and es[-1]["usage"][0]["inputTokens"] == 200


def test_a_thread_goes_on(oma):
    web(oma, [{"say": "one"}], request("first", run="r1"))
    web(oma, [{"say": "two"}], request("second", run="r2"))
    assert asked(oma) == ["first", "second"] and len(oma.sessions()) == 1
    web(oma, [{"say": "three"}], request("third", thread="other"))
    assert asked(oma) == ["third"] and len(oma.sessions()) == 2


def test_a_question_goes_to_the_app_and_its_answer_comes_back(oma):
    question = {"questions": [{"question": "Which colour?", "options": ["Red", "Blue"]}]}
    end = web(oma, [{"tools": [["ask", question]]}], request())[-1]
    [ask] = end["outcome"]["interrupts"]
    assert end["outcome"]["type"] == "interrupt" and ask["reason"] == "input_required" and "Which colour?" in ask["message"]
    answer = request("hi", run="r2", resume=[{"interruptId": ask["id"], "status": "resolved", "payload": "2"}])
    assert web(oma, [{"say": "ok"}], answer)[-1]["outcome"]["type"] == "success"
    assert asked(oma)[-1] == "Blue"


def test_a_failed_run_says_why(oma):
    es = web(oma, [], request(), OMA_MODEL="gpt-6-luna")
    assert kinds(es)[0] == "RUN_STARTED" and es[-1]["type"] == "RUN_ERROR" and "OPENAI_API_KEY" in es[-1]["message"]


def test_a_bad_request_gets_no_stream(oma):
    last = {"id": "m", "role": "assistant", "content": "x"}
    for body in ("nonsense", {"threadId": "t"}, {**request(), "messages": []}, {**request(), "messages": [last]}):
        assert web(oma, [], body) == [] and oma.code == 2 and "not an AG-UI request" in oma.err


def test_the_to_do_list_and_helpers_are_shown(oma):
    todo = {"items": [{"text": "look", "status": "doing"}]}
    es = web(oma, [{"tools": [["todo", todo], ["task", {"tasks": [{"name": "one", "task": "say hi"}]}]]}, {"say": "hi"}, {"say": "done"}], request())
    shown = [e for e in es if e["type"] == "ACTIVITY_SNAPSHOT"]
    assert shown[0]["activityType"] == "todo", oma.err
    begun, ended = (next(e for e in es if e["type"] == "SUBAGENT_" + k) for k in ("STARTED", "FINISHED"))
    assert begun["name"] == "one" and begun["subagentRunId"] == ended["subagentRunId"]


def test_a_card_goes_to_the_app_as_data(oma):
    config(oma.home / ".oma/mcp.json", s="weather")
    es = web(oma, CARD, request())
    (card,) = [e for e in es if e.get("activityType") == "a2ui-surface"]
    (message,) = card["content"]["a2ui_operations"]
    assert card["messageId"].startswith("a2ui-surface-w-") and message["createSurface"]["dataModel"]["degrees"] == 3

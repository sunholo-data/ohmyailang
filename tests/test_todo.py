"""The to-do list and questions, through the real command and a scripted model."""
import json

from test_extensions import tools
from test_oma import oma  # noqa: F401  (the fixture)
from test_screen import screen, tern, users  # noqa: F401  (the fixture)
from stub_model import limit

LIST = {"items": [{"text": "read it", "state": "done"}, {"text": "fix it", "state": "doing"}, {"text": "test it", "state": "open"}]}
STORE = {"questions": [{"question": "Which store?", "options": ["SQLite", "Redis"]}]}


def chat(oma, script, typed, *args):
    p = oma.start(script, *args)
    out, err = p.communicate(typed, timeout=limit(60))
    assert p.returncode == 0, err
    return out, err


def test_the_list_is_shown_and_kept_with_the_session(oma):
    assert oma([{"tools": [["todo", LIST], ["bash", {"command": "echo hi"}]]}, {"say": "ok"}], "hi") == 0, oma.err
    assert "> todo 1 of 3 done, now: fix it\n  ● read it\n  ◐ fix it\n  ○ test it\n" in oma.err and oma.results()[0] == "1 of 3 done, now: fix it."
    assert oma([], "--resume", "/todo") == 0 and "◐ fix it" in oma.err
    assert oma([], "/todo") == 0 and "There is no to-do list." in oma.err


def test_a_wrong_list_changes_nothing(oma):
    assert oma([{"tools": [["todo", LIST]]}, {"tools": [["todo", {"items": [{"text": "x", "state": "nearly"}]}]]}, {"say": "ok"}], "hi") == 0, oma.err
    assert "has the state nearly" in oma.results()[-1]
    assert oma([], "--resume", "/todo") == 0 and "◐ fix it" in oma.err


def test_a_question_ends_the_turn_and_the_next_line_answers_it(oma):
    out, err = chat(oma, [{"tools": [["ask", STORE]]}, {"say": "Redis it is."}], "pick one\n2\n")
    assert "Which store?" in out and "2. Redis" in out and "Redis it is." in out
    assert len(oma.stub.seen) == 2 and users(oma.stub) == ["pick one", "Redis"]
    assert oma.results()[-1] == "The person sees this now. Their next message is the answer."


def test_a_question_is_still_there_after_a_restart(oma):
    chat(oma, [{"tools": [["ask", STORE]]}], "pick one\n")
    _, err = chat(oma, [{"say": "ok"}], "/todo\nthe first, but on disk\n", "--resume")
    assert "1. SQLite" in err and users(oma.stub) == ["pick one", "the first, but on disk"]
    assert oma([{"tools": [["ask", STORE]]}], "--json", "again") == 0 and oma([{"say": "ok"}], "--resume", "1") == 0
    assert users(oma.stub)[-1] == "SQLite"


def test_after_undo_the_question_still_stands(oma):
    chat(oma, [{"tools": [["write", {"path": "f", "content": "1"}], ["ask", STORE]]}, {"say": "ok"}], "go\n/undo\n2\n")
    assert users(oma.stub)[-1] == "Redis" and not (oma.dir / "f").exists()


def test_nobody_is_asked_where_nobody_can_answer(oma):
    assert oma([{"tools": [["ask", STORE]]}, {"say": "ok"}], "hi") == 0
    assert "ask" not in tools(oma, 0) and "todo" in tools(oma, 0) and "error" in oma.results()[0]
    chat(oma, [{"say": "ok"}], "hi\n", "--no-questions")
    assert "ask" not in tools(oma)
    assert oma([{"tools": [["task", {"tasks": [{"name": "a", "task": "look"}]}]]}, {"say": "found"}, {"say": "ok"}], "--json", "hi") == 0
    assert {"ask", "todo", "task"} <= set(tools(oma, 0)) and not {"ask", "todo", "task"} & set(tools(oma, 1))


def test_the_list_and_a_question_on_the_screen(oma, screen):
    s = screen([{"tools": [["todo", LIST], ["bash", {"command": f"sleep {limit(2)}"}]]}, {"tools": [["ask", STORE]]}, {"say": "Good choice."}])
    s.type("go").enter().wait("○ test it")
    s.wait("2. Redis").wait("Type a number").rest()
    assert "○ test it" not in s.now()
    s.type("2").enter().wait("Good choice.").rest()
    assert users(s.stub) == ["go", "Redis"]


def test_a_question_is_shown_again_when_the_screen_opens(oma, screen):
    chat(oma, [{"tools": [["ask", STORE]]}], "pick one\n")
    s = screen([{"say": "Fine."}], "--resume")
    s.wait("2. Redis").type("1").enter().wait("Fine.").rest()
    assert users(s.stub)[-1] == "SQLite"


def option(s, label):
    return next((i for i, (k, props, _) in s.tree().items() if k == "button" and props.get("text") == label), None)


def test_tern_choices_fill_the_reply_and_expire_on_enter(oma, tern):
    many = {"questions": [{"question": "Which colours?", "options": ["Red", "Green", "Blue"], "several": True}]}
    s = tern([{"tools": [["ask", STORE]]}, {"tools": [["ask", many]]}, {"say": "Recorded."}])
    s.type("go").enter().wait(lambda: option(s, "Redis"))
    old = option(s, "Redis")
    reply = lambda: s.tree()["ed"][1]["text"]
    s.say(ev="action", id=option(s, "SQLite"), act="click").wait(lambda: reply() == "1")
    s.say(ev="action", id=old, act="click").wait(lambda: reply() == "2")
    assert len(s.stub.seen) == 1
    s.enter().wait(lambda: option(s, "Blue"))
    assert users(s.stub)[-1] == "Redis" and old not in s.tree()
    s.say(ev="action", id=old, act="click")
    for colour, expected in [("Red", "1"), ("Green", "1 2"), ("Green", "1"), ("Blue", "1 3")]:
        s.say(ev="action", id=option(s, colour), act="click").wait(lambda: reply() == expected)
    s.enter().wait("Recorded.")
    assert users(s.stub)[-1] == "Red\nBlue"


def test_tern_resumed_choices_leave_a_typed_answer_alone(oma, tern):
    chat(oma, [{"tools": [["ask", STORE]]}], "pick one\n")
    s = tern([{"say": "Agreed."}], "--resume")
    s.wait(lambda: option(s, "Redis"))
    s.type("on disk").say(ev="action", id=option(s, "Redis"), act="click").enter().wait("Agreed.")
    assert users(s.stub)[-1] == "on disk"


def test_tern_card_cannot_answer_a_model_question(oma, tern):
    from test_mcp import config

    config(oma.home / ".oma/mcp.json", s="order")
    s = tern([{"tools": [["mcp__s__order", {}]]}, {"tools": [["ask", STORE]]}, {"say": "Done."}])
    s.type("go").enter().wait(lambda: option(s, "Redis"))
    card = next(i for i, (k, p, _) in s.tree().items() if k == "button" and p["text"] not in STORE["questions"][0]["options"])
    s.say(ev="action", id=card, act="click").wait(lambda: "I pressed" in s.tree()["ed"][1]["text"])
    assert len(s.stub.seen) == 2 and option(s, "Redis")


def test_tern_keeps_choices_with_their_questions(oma, tern):
    questions = STORE["questions"] + [{"question": "Which formats?", "options": ["JSON", "CSV"], "several": True}]
    s = tern([{"tools": [["ask", {"questions": questions}]]}, {"say": "Saved."}])
    s.type("go").enter().wait(lambda: option(s, "CSV"))
    for label in ["CSV", "SQLite", "JSON"]:
        s.say(ev="action", id=option(s, label), act="click")
    s.enter().wait("Saved.")
    assert users(s.stub)[-1] == "Answer to Which store? SQLite\nAnswer to Which formats? CSV, JSON"

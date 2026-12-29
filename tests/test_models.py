"""Choosing a model: short names, the person's own list, the last choice, and keys fetched by a command."""
import json

import pytest

from test_oma import oma  # noqa: F401  (the fixture)
from test_screen import screen  # noqa: F401  (the fixture)

OK = [{"say": "ok"}]


def mine(oma, text):
    path = oma.dir.parent / "home/.oma/models"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    return path.parent


def asked(oma, i=-1):
    r = oma.stub.seen[i]
    return r["model"], (r.get("reasoning") or r.get("output_config") or {}).get("effort")


def test_short_names(oma):
    assert oma(OK, "-m", "luna", "hi", OPENAI_API_KEY="k") == 0 and asked(oma) == ("gpt-6-luna", None), oma.err
    assert oma(OK, "-m", "haiku", "--effort", "low", "hi", ANTHROPIC_API_KEY="k") == 0 and asked(oma) == ("claude-haiku-5-5", "low"), oma.err
    mine(oma, "# mine\nmodel deep gpt-6-luna high\nmodel luna gpt-other\n")
    assert oma(OK, "-m", "deep", "hi", OPENAI_API_KEY="k") == 0 and asked(oma) == ("gpt-6-luna", "high")
    assert oma(OK, "-m", "deep", "--effort", "low", "hi", OPENAI_API_KEY="k") == 0 and asked(oma) == ("gpt-6-luna", "low")
    assert oma(OK, "hi", OMA_MODEL="luna", OPENAI_API_KEY="k") == 0 and asked(oma) == ("gpt-other", None)
    assert oma([], "-m", "lunar", "hi") == 1 and "no model called lunar" in oma.err and "deep, luna, haiku, flash-lite" in oma.err
    assert oma([], "--effort", "hgih", "hi") == 1 and "effort is" in oma.err


def test_lists_the_models(oma):
    assert oma([], "--models", OMA_MODEL="", OPENAI_API_KEY="k") == 0
    luna, haiku, flash, free = oma.out.splitlines()
    assert "luna" in luna and "(in use)" in luna and "no key" in haiku and "no key" in flash and "no key" in free
    assert not oma.sessions()


def test_a_session_keeps_its_model(oma):
    keys = {"OPENAI_API_KEY": "k", "ANTHROPIC_API_KEY": "k"}
    assert oma(OK, "-m", "luna", "--effort", "low", "hi", **keys) == 0
    assert oma(OK, "--resume", "more", **keys) == 0 and asked(oma) == ("gpt-6-luna", "low")
    assert oma(OK, "--resume", "-m", "haiku", "more", **keys) == 0 and asked(oma) == ("claude-haiku-5-5", None)
    assert oma(OK, "--resume", "more", **keys) == 0 and asked(oma) == ("claude-haiku-5-5", None)
    assert oma(OK, "new", OMA_MODEL="", **keys) == 0 and asked(oma) == ("gpt-6-luna", None)  # -m was for that session


def test_a_missing_key_is_said_before_anything_is_saved(oma):
    assert oma([], "-m", "haiku", "hi") == 1 and "claude-haiku-5-5 needs ANTHROPIC_API_KEY; set it" in oma.err
    assert not oma.sessions()


def test_a_key_can_come_from_a_command(oma):
    home = mine(oma, "key ANTHROPIC_API_KEY  echo ran >> ~/.oma/ran; printf 'k-%s' \"a b\"\n")
    assert oma([{"tools": [["bash", {"command": "echo key=$ANTHROPIC_API_KEY"}]]}, {"say": "ok"}], "-m", "haiku", "hi") == 0, oma.err
    assert oma.stub.keys[-1] == "k-a b" and (home / "ran").read_text() == "ran\n"
    assert "k-a b" not in oma.out + oma.err + oma.sessions()[0].read_text()
    assert oma(OK, "hi") == 0 and oma(OK, "-m", "haiku", "hi", ANTHROPIC_API_KEY="own") == 0 and oma.stub.keys[-1] == "own"
    assert (home / "ran").read_text() == "ran\n"  # not run for another model, or when the key is set
    mine(oma, "key ANTHROPIC_API_KEY false\n")
    assert oma([], "-m", "haiku", "hi") == 1 and "the command for it in ~/.oma/models gave nothing" in oma.err


def test_switching_on_the_screen(oma, screen):
    home = mine(oma, "model stub ollama:stub\nmodel other ollama:other\nkey ANTHROPIC_API_KEY echo k\n")
    s = screen([{"say": "first reply"}], OMA_MODEL="")
    s.wait("ollama:stub")
    s.type("/model").enter().wait("ollama:stub  (in use)").wait("gpt-6-luna  (no key)")
    s.type("/model 2").enter().wait("next message goes to ollama:other")
    s.type("/model haiku").enter().wait("goes to claude-haiku-5-5.")
    s.type("/effort low").enter().wait("goes to claude-haiku-5-5 · low")
    s.type("/effort lots").enter().wait("effort is none")
    s.type("hi").enter().wait("first reply")
    assert asked(oma) == ("claude-haiku-5-5", "low") and s.stub.keys == ["k"]
    s.wait("λ claude-haiku-5-5 · low")
    s.type("/model nope").enter().wait("no model called nope")
    s.type("/model luna").enter().wait("needs OPENAI_API_KEY, which is not set")
    s.type("hello").enter().wait("gpt-6-luna needs OPENAI_API_KEY; set it")
    s.type("/model other").enter().rest()  # text straight after Enter would count as pasted
    s.type("/quit").enter().close()
    assert oma(OK, "hi", OMA_MODEL="") == 0 and asked(oma)[0] == "other", oma.err  # the last choice there
    assert (home / "last-model").read_text() == "ollama:other\n\n"


def test_screen_opens_without_the_key(oma, screen):
    s = screen([{"say": "hello there"}], OMA_MODEL="haiku")
    s.type("hi").enter().wait("needs ANTHROPIC_API_KEY")
    s.type("/model ollama:stub").enter().rest()
    s.type("hi").enter().wait("hello there")


def test_resuming_a_switched_session(oma, screen):
    assert oma(OK, "hi") == 0
    s = screen([], "--resume")
    s.type("/model ollama:other").enter().wait("goes to ollama:other")
    assert s.type("/quit").enter().close() == 0
    assert oma(OK, "--resume", "more") == 0 and asked(oma)[0] == "other"

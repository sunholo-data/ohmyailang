"""Making room in a long conversation, through the real command and a scripted model."""
import json
import shutil

import pytest

from test_extensions import SHIPPED, folder, tools
from test_oma import oma  # noqa: F401  (the fixture)

LIMIT = ["--context", "4000"]
ASK = "first write down every fact"


def noted(tokens=4200):
    return {"say": "NOTES: 42. " + "The files a and b hold lines of numbers. " * 3, "tools": [["bash", {"command": "true"}]], "in": tokens}


def big(oma, *names, lines=400):
    for n in names:
        (oma.dir / n).write_text("".join(f"{n} line {i}\n" for i in range(lines)))


def read(name, **more):
    return {"tools": [["read", {"path": name}]], **more}


def left_out(results):
    return [r.startswith("[Left out to save room: ") for r in results]


def test_old_results_are_left_out_and_come_back_with_recall(oma):
    big(oma, "a", "b", "c")
    assert oma([read("a"), read("b", **{"in": 2000}), read("c", **{"in": 2200}), noted(), {"tools": [["recall", {"n": 1}]]}, {"say": "ok"}], *LIMIT, "remember 42") == 0, oma.err
    assert [left_out(oma.results(i)) for i in range(5)] == [[], [False], [False] * 2, [False] * 3, [True, True, False, False]]
    assert [ASK in json.dumps(r) for r in oma.stub.seen] == [False] * 3 + [True] * 3
    note, back = oma.results(5)[0], oma.results(5)[4]
    assert '{"path":"a"}' in note.replace(": ", ":") and "401 lines" in note and "n 1 returns" in note
    assert back.startswith(oma.results(1)[0]) and "a line 399" in back and "write in your reply the facts" in back
    assert ["recall" in tools(oma, i) for i in range(6)] == [False] * 4 + [True] * 2
    assert oma.err.count("made room: left out") == 1
    last = oma.stub.seen[5]["messages"]
    assert last[1]["content"] == "remember 42" and any((m["content"] or "").startswith("NOTES: 42") for m in last)
    asked = [c["id"] for m in last for c in m.get("tool_calls") or []]
    assert asked == [m["tool_call_id"] for m in last if m["role"] == "tool"] and len(asked) == 5
    assert oma.sessions()[0].read_text().count("a line 399") == 2  # the session lost nothing


def test_a_reply_with_only_notes_does_not_end_the_job(oma):
    big(oma, "a", "b")
    assert oma([read("a"), read("b", **{"in": 2200}), {"say": "NOTES", "in": 4200}, {"say": "done"}], *LIMIT, "go") == 0
    assert len(oma.stub.seen) == 4 and "Go on with the task" in oma.stub.seen[3]["messages"][-1]["content"]
    assert left_out(oma.results())[0] and oma.out.strip().endswith("done")


def test_what_was_left_out_stays_out_after_a_resume(oma):
    big(oma, "a", "b")
    assert oma([read("a"), read("b", **{"in": 2200}), noted(3800), {"say": "ok"}], *LIMIT, "go") == 0
    sent = oma.stub.seen[3]["messages"]
    assert left_out(oma.results()) == [True, True, False]
    assert oma([{"tools": [["recall", {"n": 9}], ["recall", {}]]}, {"say": "ok"}], "--resume", "more") == 0
    assert oma.stub.seen[0]["messages"][:len(sent)] == sent and "recall" in tools(oma, 0)
    assert "no tool result with that number" in oma.results()[3] and 'argument "n" is missing' in oma.results()[4]


LOCAL = {"parameters": "num_ctx                        16384", "model_info": {"g.context_length": 262144}}
CLOUD = {"model_info": {"d.context_length": 1048576}}


@pytest.mark.parametrize("model,size,flags,limit", [
    ("ollama:small", LOCAL, [], 12288), ("ollama:big:cloud", CLOUD, [], 400000), ("ollama:big:cloud", CLOUD, ["--context", "5000"], 5000),
    ("ollama:big", CLOUD, [], 100000), ("ollama:gone", None, [], 100000), ("claude-haiku-5-5", CLOUD, [], 100000)])
def test_the_limit_fits_the_model(oma, model, size, flags, limit):
    oma.size = size
    assert oma([{"say": "ok"}], "--json", "-m", model, *flags, "go", ANTHROPIC_API_KEY="sk-test") == 0, oma.err
    assert [json.loads(l)["limit"] for l in oma.out.splitlines() if '"limit"' in l] == [limit]
    assert oma.stub.asked == ([model[7:]] if model.startswith("ollama:") and not flags else [])


def test_a_small_model_makes_room_in_time_and_no_notes_means_nothing_is_left_out(oma):
    big(oma, "a", "b", lines=900)
    oma.size = LOCAL
    silent = {"say": "", "tools": [["bash", {"command": "true"}]], "in": 13000}
    assert oma([read("a"), read("b"), silent, silent, noted(13000), {"say": "ok"}], "-m", "ollama:small", "go") == 0, oma.err
    asked = [sum("Old tool results are about to be left out" in (m["content"] or "") or ASK in (m["content"] or "") for m in r["messages"]) for r in oma.stub.seen]
    assert asked == [0, 0, 0, 1, 2, 2], (asked, oma.err)
    assert left_out(oma.results(4))[:2] == [False, False] and True in left_out(oma.results(5))


def test_nothing_happens_below_the_limit(oma):
    big(oma, "a", "b")
    assert oma([read("a"), read("b", **{"in": 2000}), {"say": "ok"}], "--context", "50000", "go") == 0
    assert left_out(oma.results()) == [False, False] and "recall" not in tools(oma) and "room" not in oma.err


def test_new_results_too_big_to_fit_are_shortened_and_the_rest_can_be_had(oma):
    big(oma, "a", "b", "c", lines=900)
    (oma.dir / "small").write_text("tiny")
    script = [{"tools": [["read", {"path": n}] for n in ["a", "small", "b", "c"]]}, {"tools": [["recall", {"n": 3, "from": 4000}]]}, {"say": "ok"}]
    assert oma(script, *LIMIT, "go") == 0, oma.err
    a, small, b, c = oma.results(1)
    assert "tiny" in small and "not shown" not in small
    assert all(f"{n} line 0\n" in t and f"{n} line 899" in t and f"{n} line 450\n" not in t for n, t in zip("abc", (a, b, c)))
    assert 9000 < sum(map(len, oma.results(1))) <= 12000 and "3 new tool results were too long to fit" in oma.err
    assert "recall" in tools(oma, 1) and "b line 899" in oma.results(2)[4] and "b line 0\n" not in oma.results(2)[4]
    assert "b line 450" in oma.sessions()[0].read_text()  # the session lost nothing


def test_a_refusal_caused_by_new_results_is_recovered(oma):
    big(oma, "a", "b", lines=3000)
    no = {"status": 400, "why": "prompt is too long: 210000 tokens > 200000 maximum"}
    assert oma([{"tools": [["read", {"path": n}] for n in "ab"]}, no, no, {"say": "ok"}], "go") == 0, oma.err
    sizes = [sum(map(len, oma.results(i))) for i in (1, 2, 3)]
    assert sizes[1] <= sizes[0] / 2 + 10 and sizes[2] <= sizes[1] / 2 + 10


def test_a_small_saving_is_not_worth_it(oma):
    (oma.dir / "a").write_text("x" * 1200)
    big(oma, "b")
    assert oma([read("a"), read("b", **{"in": 3000}), {"say": "ok"}], *LIMIT, "go") == 0
    assert left_out(oma.results()) == [False, False] and ASK not in json.dumps(oma.stub.seen) and "made room" not in oma.err


@pytest.mark.parametrize("model,why", [("ollama:stub", "prompt is too long: 210000 tokens > 200000 maximum"), ("ollama:stub", "maximum context length is 9"),
                                       ("gpt-6-luna", "Your input exceeds the context window of this model."),
                                       ("claude-haiku-5-5", "prompt is too long: 1100000 tokens > 1000000 maximum"),
                                       ("gemini-3.5-flash-lite", "The input token count (1100000) exceeds the maximum number of tokens allowed (1048576).")])
def test_a_refusal_for_length_is_recovered(oma, model, why):
    big(oma, "a", "b")
    assert oma([read("a"), read("b"), {"status": 400, "why": why}, {"say": "ok"}], "-m", model, "go", OPENAI_API_KEY="k", ANTHROPIC_API_KEY="k", GEMINI_API_KEY="k") == 0, oma.err
    last = json.dumps(oma.stub.seen[3])
    assert why in oma.err and "Left out to save room" in last and "a line 399" not in last and "b line 399" in last
    assert "secret-0" in last or model == "ollama:stub"


def test_a_refusal_that_can_not_be_helped_ends_the_run(oma):
    assert oma([{"status": 400, "why": "prompt is too long"}] * 9, "go") == 1
    assert len(oma.stub.seen) == 1 and "nothing more can be left out" in oma.err


def test_an_extension_picks_instead(oma):
    shutil.copy(SHIPPED / "keep_edits.ail", folder(oma))
    big(oma, "a", "b", "c")
    assert oma([read("a"), {"tools": [["write", {"path": "w", "content": "hi"}]]}, read("b"), read("c", **{"in": 2200}), noted(), {"say": "ok"}], *LIMIT, "go") == 0, oma.err
    assert left_out(oma.results()) == [True, False, True, True, False]


@pytest.mark.parametrize("answer,want", [
    ('"2, 4, 99, x"', [False, True, False, False]),  # 4 is not seen yet and 99 does not exist
    ('""', [False] * 4),
    ('show(1 / (a.target - a.target))', [True, True, False, False]),  # it crashes, so the built-in way is used
])
def test_the_rules_hold_for_any_method(oma, answer, want):
    (folder(oma) / "m.ail").write_text("module m\nexport pure func on_compact(a: { results: string, target: int, tokens: int }) -> string = " + answer + "\n")
    big(oma, "a", "b", "c")
    assert oma([read("a"), read("b"), read("c", **{"in": 2200}), noted(), {"say": "ok"}], *LIMIT, "go") == 0
    assert left_out(oma.results()) == want, oma.err
    assert ("extension m failed" in oma.err) == ("target" in answer)


def test_a_method_that_picks_nothing_can_not_block_a_recovery(oma):
    (folder(oma) / "m.ail").write_text('module m\nexport pure func on_compact(a: { results: string, target: int, tokens: int }) -> string = ""\n')
    big(oma, "a", "b")
    assert oma([read("a"), read("b"), {"status": 400, "why": "prompt is too long"}, {"say": "ok"}], "go") == 0
    assert left_out(oma.results()) == [True, False]


def test_a_method_from_a_package(oma):
    import subprocess
    pk = oma.dir.parent / "second_only"
    pk.mkdir()
    (pk / "ailang.toml").write_text('[package]\nname = "me/second_only"\nversion = "0.1.0"\nedition = "1"\nmodule_prefix = "second_only"\n\n[exports]\nmodules = ["second_only/pick"]\n')
    (pk / "second_only").mkdir()
    (pk / "second_only/pick.ail").write_text('module second_only/pick\nexport pure func pick(results: string) -> string = "2"\n')
    d = folder(oma)
    (d / "ailang.toml").write_text(f'[package]\nname = "me/extensions"\nversion = "0.1.0"\nedition = "1"\n\n[dependencies]\n"me/second_only" = {{ path = "{pk}" }}\n')
    lock = subprocess.run(["ailang", "lock"], cwd=d, capture_output=True, text=True)
    assert lock.returncode == 0, lock.stderr + lock.stdout
    (d / "m.ail").write_text("module m\nimport pkg/me/second_only/pick (pick)\nexport pure func on_compact(a: { results: string, target: int, tokens: int }) -> string = pick(a.results)\n")
    big(oma, "a", "b", "c")
    assert oma([read("a"), read("b"), read("c", **{"in": 2200}), noted(), {"say": "ok"}], *LIMIT, "go") == 0
    assert left_out(oma.results()) == [False, True, False, False], oma.err


def test_the_person_can_ask_for_it(oma):
    assert oma([], "-m", "ollama:stub", "/compact") == 0
    assert "nothing to leave out" in oma.err and not oma.stub.seen
    big(oma, "a", "b")
    assert oma([read("a"), read("b"), {"say": "ok"}], "go") == 0
    assert oma([], "--resume", "/compact") == 0 and "made room" in oma.err
    assert oma([{"say": "ok"}], "--resume", "more") == 0
    assert left_out(oma.results())[0]


def test_asking_again_goes_on_from_there(oma):
    log = oma.dir.parent / "log"
    (folder(oma) / "m.ail").write_text('module m\nimport std/fs (appendFile)\nexport func on_compact(a: { results: string, target: int, tokens: int }) -> string ! {FS} {\n'
                                       f'  appendFile("{log}", "${{show(a.tokens)}} ${{a.results}}\\n--\\n")\n  "1"\n}}\n')
    big(oma, "a", "b")
    assert oma([read("a"), read("b"), {"say": "ok", "in": 9000}], "go") == 0
    for _ in range(2):
        assert oma([], "--resume", "/compact") == 0 and "left out 1 old" in oma.err
    first, second = [x.strip().split(" ", 1) for x in log.read_text().split("--\n")[:2]]
    assert first[0] == "9006" and 7000 < int(second[0]) < 8000
    assert first[1].count('"n":') == 2 and second[1].count('"n":') == 1 and '"n":2' in second[1]
    assert oma([], "--resume", "/compact") == 0 and "nothing to leave out" in oma.err


def test_nothing_goes_before_the_notes_are_written(oma):
    big(oma, "a", "b")
    assert oma([read("a"), read("b", **{"in": 2200}), {"status": 503}, noted(), {"say": "ok"}], *LIMIT, "go") == 0
    assert left_out(oma.results(3)) == [False, False] and left_out(oma.results(4))[0]


def test_a_method_that_picks_nothing_can_not_keep_the_job_going(oma):
    (folder(oma) / "m.ail").write_text('module m\nexport pure func on_compact(a: { results: string, target: int, tokens: int }) -> string = ""\n')
    big(oma, "a", "b")
    assert oma([read("a"), read("b", **{"in": 2200})] + [{"say": "done", "in": 4200}] * 9, *LIMIT, "go") == 0
    assert len(oma.stub.seen) == 4


def test_a_recalled_result_does_not_ask_for_another_recall(oma):
    big(oma, "a")
    assert oma([read("a"), {"tools": [["recall", {"n": 1}]]}, {"tools": [["recall", {"n": 2}]]}, {"say": "ok"}], "go") == 0
    assert [r.count("will be left out again") for r in oma.results()] == [0, 1, 1]
    for _ in range(3):
        oma([], "--resume", "/compact")
    assert oma([{"say": "ok"}], "--resume", "more") == 0
    assert [r.startswith("[Left out again: recall") for r in oma.results()] == [False, True, True] and left_out(oma.results())[0]


def test_an_open_call_is_closed_even_if_its_id_comes_back(oma):
    big(oma, "a")
    assert oma([read("a"), {"say": "ok"}], "go") == 0
    session = oma.sessions()[0]
    session.write_text("".join(r + "\n" for r in session.read_text().splitlines() if '"role":"tool"' not in r))
    assert oma([read("a"), {"say": "ok"}], "--resume", "again") == 0
    assert [r[:20] for r in oma.results()] == ["error: the run stopp", oma.results()[1][:20]] and "a line 1" in oma.results()[1]

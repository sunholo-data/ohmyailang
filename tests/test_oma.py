"""Runs the real `oma` command against a scripted model: python3 -m pytest -q tests"""
import hashlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import time

import pytest

from stub_model import limit, Stub

OMA = pathlib.Path(__file__).parent.parent / "bin" / "oma"


def stub_env(stub):
    return {"OLLAMA_HOST": stub.url, "AILANG_OLLAMA_ENDPOINT": stub.url, "OMA_OPENAI_URL": stub.url + "/v1", "OMA_CLAUDE_URL": stub.url + "/v1", "OMA_GEMINI_URL": stub.url + "/v1beta", "OMA_VERTEX_URL": stub.url}


def group(oma):
    """What still runs of a command that wrote its number to the file `pid`. A search by its text can miss it: some shells turn into their last program."""
    n = (oma.dir / "pid").read_text().strip()
    return [l for l in subprocess.run(["ps", "-axo", "pgid=,command="], capture_output=True, text=True).stdout.splitlines() if l.split()[0] == n]


@pytest.fixture
def oma(tmp_path):
    work, home = tmp_path / "work", tmp_path / "home"
    work.mkdir(), home.mkdir(), (work / ".git").mkdir()
    for cache in (".ailang/cache/registry", ".cache/ailang/compile"):  # shared, or every test would download and compile everything again
        real = pathlib.Path.home() / cache
        real.mkdir(parents=True, exist_ok=True), (home / cache).parent.mkdir(parents=True)
        (home / cache).symlink_to(real)

    class Run:
        dir, exe, home = work, OMA, tmp_path / "home"

        size = None  # what the stub's /api/show says

        def start(self, script, *args, **env):
            self.stub = Stub(script)
            self.stub.size = self.size
            env = {"PATH": os.environ["PATH"], "AILANG_MCP_URL": "http://127.0.0.1:9/", "HOME": str(home), "OMA_MODEL": "ollama:stub",
                   "OLLAMA_HOST": self.stub.url, "AILANG_OLLAMA_ENDPOINT": self.stub.url, "OMA_OPENAI_URL": self.stub.url + "/v1", "OMA_CLAUDE_URL": self.stub.url + "/v1", "OMA_GEMINI_URL": self.stub.url + "/v1beta", "OMA_VERTEX_URL": self.stub.url, **env}
            return subprocess.Popen([self.exe, *args], cwd=work, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        def __call__(self, script, *args, **env):
            p = self.start(script, *args, **env)
            self.out, self.err = p.communicate(timeout=limit(60))
            return p.returncode

        def results(self, request=-1):
            return [m["content"] for m in self.stub.seen[request]["messages"] if m["role"] == "tool"]

        def sessions(self):
            return sorted(home.glob(".oma/sessions/*/*.jsonl"))

    return Run()


def test_does_a_job(oma):
    (oma.dir / "a.py").write_text("x = 1\nprint(x)\n")
    code = oma([
        {"tools": [["read", {"path": "a.py"}], ["glob", {"pattern": "*.py"}], ["grep", {"pattern": "x = [0-9]"}]]},
        {"tools": [["edit", {"path": "a.py", "old": "x = 1", "new": "x = 2"}], ["write", {"path": "new/b.txt", "content": "hi"}]]},
        {"tools": [["bash", {"command": "python3 a.py; echo oops >&2; exit 3"}]]},
        {"say": "Changed x to 2."},
    ], "change x")
    assert code == 0, oma.err
    assert oma.out.strip() == "Changed x to 2."
    assert (oma.dir / "a.py").read_text() == "x = 2\nprint(x)\n"
    assert (oma.dir / "new/b.txt").read_text() == "hi"
    read, glob, grep, edit, write, bash = oma.results()
    assert read.startswith("1\tx = 1\n2\tprint(x)")
    assert "a.py" in glob and "a.py:1:x = 1" in grep
    assert edit == "edited a.py" and "new/b.txt" in write
    assert bash == "2\noops\n\n[exit 3]"
    assert "4 steps, 400 tokens in" in oma.err


def test_system_prompt_has_project_instructions(oma):
    (oma.dir / "AGENTS.md").write_text("Always use tabs.")
    assert oma([{"say": "ok"}], "hi") == 0
    first = oma.stub.seen[0]["messages"]
    assert first[0]["role"] == "system" and "Always use tabs." in first[0]["content"]
    assert first[1]["content"] == "hi"
    assert {t["function"]["name"] for t in oma.stub.seen[0]["tools"]} == {"read", "write", "edit", "bash", "grep", "glob", "web_fetch", "task", "todo", "show", "skill", "make_harness"}


def test_bad_calls_get_an_answer_the_model_can_use(oma):
    (oma.dir / "a").write_text("same same")
    assert oma([{"tools": [["edit", {"path": "a", "old": "same", "new": "x"}], ["fly", {}], ["read", '{"path":'], ["read", {"path": "none"}]]}, {"say": "ok"}], "go") == 0
    twice, unknown, broken, missing = oma.results()
    assert "occurs 2 times" in twice and "no tool named fly" in unknown
    assert "not valid JSON" in broken and missing.startswith("error:")
    assert (oma.dir / "a").read_text() == "same same"


def test_ailang_files_come_back_checked(oma):
    good = "module {}\nexport pure func half(n: int) -> int ! {{}}\nrequires {{ n >= 0 }}\nensures {{ result <= n }}\n{{\n  {}\n}}\n"
    assert oma([{"tools": [["write", {"path": "a.ail", "content": good.format("a", "n / 2")}],
                           ["write", {"path": "b.ail", "content": good.format("b", "n + 1")}],
                           ["write", {"path": "c.ail", "content": good.format("c", '"no"')}]]}, {"say": "ok"}], "go") == 0
    proved, wrong, broken = oma.results()
    assert "check and verify passed" in proved
    assert "verify failed" in wrong and "Counterexample" in wrong
    assert "ailang check failed" in broken


def test_commands_see_only_the_variables_they_need(oma):
    env = {"OPENAI_API_KEY": "sk-secret", "DB_PASSWORD": "pw-secret", "GOPATH": "go-path", "GH_TOKEN": "named-1", "AWS_PROFILE": "named-2"}
    look = [{"tools": [["bash", {"command": "env"}]]}, {"say": "ok"}]
    assert oma(look, "go", **env) == 0
    few = oma.results()[-1]
    assert oma(look, "go", OMA_KEEP="GH_TOKEN, AWS_PROFILE", **env) == 0
    more = oma.results()[-1]
    assert "HOME=" in few and "go-path" in few and "secret" not in few + more and "named" not in few
    assert "GH_TOKEN=named-1" in more and "AWS_PROFILE=named-2" in more


def test_tries_again_after_an_outage(oma):
    assert oma([{"status": 503}, {"say": "back"}], "go") == 0, oma.err
    assert oma.out.strip() == "back"


def test_stops_at_the_step_limit_and_resumes(oma):
    assert oma([{"tools": [["bash", {"command": "echo one"}]]}], "--max-steps", "1", "go") == 2
    assert "--resume" in oma.err
    assert oma([{"say": "done"}], "--resume", "carry on") == 0, oma.err
    roles = [m["role"] for m in oma.stub.seen[0]["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "user"]
    assert "may have partly run" in oma.results(0)[0]
    assert len(oma.sessions()) == 1


def test_interrupt_stops_the_model_worker_and_keeps_the_session(oma):
    p = oma.start([{"delay": 20}], "go")
    deadline = time.time() + limit(15)
    while not oma.stub.seen and time.time() < deadline:
        time.sleep(0.02)
    session = str(oma.sessions()[0])
    workers = lambda: subprocess.run(["pgrep", "-f", session], capture_output=True, text=True).stdout.split()
    assert workers()
    begun = time.time()
    p.send_signal(signal.SIGINT)
    p.communicate(timeout=limit(10))
    assert p.returncode != 0 and time.time() - begun < 5
    time.sleep(0.3)
    assert not workers()
    assert oma([{"say": "hello again"}], "--resume", "still there?") == 0, oma.err
    assert [m["content"] for m in oma.stub.seen[0]["messages"]][1:] == ["go", "still there?"]


def test_cut_off_reply_is_not_success(oma):
    assert oma([{"say": "half", "finish": "length"}], "go") == 2


def test_model_text_cannot_drive_the_terminal(oma):
    assert oma([{"say": "a\x1b]0;title\x07\x0e\x7f\x9f\u202eb مرحبا שלום 日本語 👩‍💻"}], "go") == 0
    assert oma.out.strip() == "a]0;titleb مرحبا שלום 日本語 👩‍💻"


def test_runs_through_a_link(oma, tmp_path):
    oma.exe = tmp_path / "oma"
    oma.exe.symlink_to(OMA)
    assert oma([{"say": "hi"}], "go") == 0, oma.err


def test_help_and_needs_a_model(oma):
    for flag in ("--help", "-h"):
        assert oma([], flag) == 0 and "usage:" in oma.out and oma.err == "" and not oma.stub.seen
    readme = (pathlib.Path(__file__).parent.parent / "README.md").read_text()
    flag_lines = [l.strip() for l in oma.out.splitlines() if l.startswith("  -")]
    assert len(flag_lines) >= 25
    for line in flag_lines:
        for tok in line.split("  ")[0].replace(",", " ").split():
            if tok.startswith("-"):
                assert tok in readme, f"{tok} in --help is missing from README.md"
    assert oma([], "go", OMA_MODEL="") == 1 and "no model can run yet" in oma.err
    assert not oma.stub.seen


@pytest.mark.parametrize("args,named", [
    (["--modles"], "--modles"),
    (["-x", "hi"], "-x"),
    (["-m"], "-m"),
    (["-m", "--resume"], "-m"),
    (["--jobs-of", "x"], "--jobs-of"),
])
def test_bad_flags_do_not_call_the_model(oma, args, named):
    assert oma([], *args) == 1
    assert named in oma.err
    assert not oma.stub.seen


def test_dashes_in_prompts(oma):
    assert oma([{"say": "ok"}], "--", "--modles") == 0, oma.err
    assert oma.stub.seen[0]["messages"][1]["content"] == "--modles"
    assert oma([{"say": "ok"}], "fix --help and -v") == 0, oma.err
    assert oma.stub.seen[0]["messages"][1]["content"] == "fix --help and -v"


def tag_of(text):
    return hashlib.sha256(text.encode()).hexdigest()[:4]


def lines(path, seen, *changes):
    return ["edit", {"path": path, "tag": tag_of(seen), "changes": [dict(zip(("first", "last", "text"), c)) for c in changes]}]


def test_line_edits(oma):
    old = "one\ntwo\nthree\nfour\n"
    new = "one\nTWO\n2.5\nthree\nend\n"
    (oma.dir / "a").write_text(old)
    assert oma([{"tools": [["read", {"path": "a"}]]},
                {"tools": [lines("a", old, (2, 2, "TWO\n2.5"), (4, 4, "end"))]},
                {"tools": [lines("a", new, (1, 0, "zero"))]},   # the tag comes from the last edit
                {"say": "ok"}], "--edit", "lines", "go") == 0
    read, first, second = oma.results()
    assert read.startswith(f"[a#{tag_of(old)}]\n1\tone\n")
    assert first.startswith(f"[a#{tag_of(new)}]\nedited a") and "2\tTWO\n3\t2.5" in first
    assert (oma.dir / "a").read_text() == "zero\n" + new
    edit = next(t for t in oma.stub.seen[0]["tools"] if t["function"]["name"] == "edit")
    assert set(edit["function"]["parameters"]["properties"]) == {"path", "tag", "changes"}


def test_line_edits_follow_moved_lines_and_refuse_changed_ones(oma):
    old = "one\ntwo\nthree\nfour\n"
    (oma.dir / "a").write_text(old)
    assert oma([{"tools": [["read", {"path": "a"}]]},
                {"tools": [["bash", {"command": "printf 'top\\none\\ntwo\\nthree\\nFOUR\\n' > a"}],
                           lines("a", old, (4, 4, "lost")),
                           lines("a", "never read", (1, 1, "lost")),
                           lines("a", old, (2, 2, "TWO"))]},
                {"say": "ok"}], "--edit", "lines", "go") == 0
    _, _, changed, unknown, moved = oma.results()
    assert "these lines changed" in changed and "is not from this file" in unknown
    assert "edited a" in moved
    assert (oma.dir / "a").read_text() == "top\none\nTWO\nthree\nFOUR\n"


def test_resume_keeps_the_edit_tactic(oma):
    assert oma([{"say": "ok"}], "--edit", "lines", "go") == 0
    assert oma([{"say": "ok"}], "--resume", "more") == 0
    edit = next(t for t in oma.stub.seen[0]["tools"] if t["function"]["name"] == "edit")
    assert "tag" in edit["function"]["parameters"]["properties"]
    assert oma([], "--resume", "--edit", "text", "more") == 1 and "edits by lines" in oma.err


def test_a_tag_only_works_for_its_own_file(oma):
    (oma.dir / "a").write_text("one\n")
    (oma.dir / "b").write_text("zero\none\n")
    assert oma([{"tools": [["read", {"path": "a"}], lines("b", "one\n", (1, 1, "lost"))]}, {"say": "ok"}], "--edit", "lines", "go") == 0
    assert "is not from this file" in oma.results()[1]
    assert (oma.dir / "b").read_text() == "zero\none\n"


def test_counts_hidden_reasoning(oma):
    assert oma([{"tools": [["glob", {"pattern": "*"}]]}, {"say": "ok"}], "go") == 0
    assert "12 out, 8 thinking" in oma.err   # 10 tokens a step, 4 of them hidden
    rows = [json.loads(l) for l in oma.sessions()[0].read_text().splitlines()]
    assert [r["usage"] for r in rows if "usage" in r] == [{"in": 100, "cached": 0, "thinking": 4, "out": 6}] * 2
    assert not list(oma.sessions()[0].parent.glob("*.thinking"))


GPT = {"OMA_MODEL": "gpt-6-luna", "OPENAI_API_KEY": "sk-test"}


def test_openai_does_a_job_and_gets_its_reasoning_back(oma):
    (oma.dir / "AGENTS.md").write_text("Use tabs.")
    (oma.dir / "a").write_text("one\n")
    assert oma([{"tools": [["read", {"path": "a"}], ["bash", {"command": "echo key=$OPENAI_API_KEY"}]]},
                {"tools": [["edit", {"path": "a", "old": "one", "new": "two"}]]}, {"say": "Done."}], "go", **GPT) == 0, oma.err
    assert (oma.dir / "a").read_text() == "two\n" and oma.out.strip() == "Done."
    first, second, third = oma.stub.seen
    assert "Use tabs." in first["instructions"] and first["store"] is False and first["input"][0]["role"] == "user"
    assert [t["name"] for t in first["tools"]][:2] == ["read", "write"] and first["tools"][0]["parameters"]["type"] == "object"
    assert [i["type"] for i in second["input"]] == ["message", "reasoning", "function_call", "function_call", "function_call_output", "function_call_output"]
    assert second["input"][1]["encrypted_content"] == "secret-0" and "one" in second["input"][4]["output"]
    assert second["input"][5]["output"].startswith("key=\n")
    assert [i.get("encrypted_content") for i in third["input"] if i["type"] == "reasoning"] == ["secret-0", "secret-1"]
    assert first["prompt_cache_key"] == third["prompt_cache_key"]
    assert "3 steps, 300 tokens in (180 cached), 18 out, 12 thinking" in oma.err


CLAUDE = {"OMA_MODEL": "claude-haiku-5-5", "ANTHROPIC_API_KEY": "sk-test"}


def test_claude_does_a_job_and_gets_its_reasoning_back(oma):
    (oma.dir / "AGENTS.md").write_text("Use tabs.")
    (oma.dir / "a").write_text("one\n")
    assert oma([{"tools": [["read", {"path": "a"}], ["bash", {"command": "echo key=$ANTHROPIC_API_KEY"}]]},
                {"tools": [["edit", {"path": "a", "old": "one", "new": "two"}]]}, {"say": "Done."}], "go", "--effort", "low", **CLAUDE) == 0, oma.err
    assert (oma.dir / "a").read_text() == "two\n" and oma.out.strip() == "Done."
    first, second, third = oma.stub.seen
    assert "Use tabs." in first["system"][0]["text"] and first["output_config"] == {"effort": "low"} and [m["role"] for m in first["messages"]] == ["user"]
    assert [t["name"] for t in first["tools"]][:2] == ["read", "write"] and first["tools"][0]["input_schema"]["type"] == "object"
    assert [[b["type"] for b in m["content"]] for m in second["messages"]] == [["text"], ["thinking", "tool_use", "tool_use"], ["tool_result", "tool_result"]]
    results = second["messages"][2]["content"]
    assert "one" in results[0]["content"] and results[1]["content"].startswith("key=\n")
    assert [b["signature"] for m in third["messages"] for b in m["content"] if b["type"] == "thinking"] == ["secret-0", "secret-1"]
    assert "3 steps, 300 tokens in (180 cached), 18 out, 12 thinking" in oma.err


@pytest.mark.parametrize("old", [False, True])
def test_a_session_can_change_provider(oma, old):
    (oma.dir / "a").write_text("one\n")
    reading = {"tools": [["read", {"path": "a"}]]}
    assert oma([reading, {"say": "ok"}], "go", **GPT) == 0, oma.err
    if old:  # sessions used not to say whose step it was
        path = oma.sessions()[0]
        path.write_text(path.read_text().replace('"by":"openai",', ""))
        assert '"native_for"' in path.read_text() and '"by"' not in path.read_text()
    assert oma([reading, {"say": "ok"}], "--resume", "-m", "claude-haiku-5-5", "again", ANTHROPIC_API_KEY="k") == 0, oma.err
    sent = oma.stub.seen[1]["messages"]
    assert [b["type"] for m in sent for b in m["content"]] == ["text", "tool_use", "tool_result", "text", "text", "thinking", "tool_use", "tool_result"]
    assert oma([{"say": "ok"}], "--resume", "-m", "gpt-6-luna", "back", OPENAI_API_KEY="k") == 0, oma.err
    assert [i["type"] for i in oma.stub.seen[0]["input"]].count("reasoning") == 1 and "signature" not in json.dumps(oma.stub.seen[0])


GEMINI = {"OMA_MODEL": "gemini-3.5-flash-lite", "GEMINI_API_KEY": "sk-test"}


def test_gemini_does_a_job_and_gets_its_reasoning_back(oma):
    (oma.dir / "AGENTS.md").write_text("Use tabs.")
    (oma.dir / "a").write_text("one\n")
    assert oma([{"tools": [["read", {"path": "a"}], ["bash", {"command": "echo key=$GEMINI_API_KEY"}]]},
                {"tools": [["edit", {"path": "a", "old": "one", "new": "two"}]]}, {"say": "Done."}], "go", "--effort", "low", **GEMINI) == 0, oma.err
    assert (oma.dir / "a").read_text() == "two\n" and oma.out.strip() == "Done."
    first, second, third = oma.stub.seen
    assert "Use tabs." in first["system_instruction"] and first["generation_config"] == {"thinking_level": "low", "stream_function_call_arguments": True, "tool_choice": "validated"}
    assert [t["name"] for t in first["tools"]][:2] == ["read", "write"] and first["tools"][0]["parameters"]["type"] == "object"
    assert [s["type"] for s in second["input"]] == ["user_input", "thought", "function_call", "function_call", "function_result", "function_result"]
    read, bash = second["input"][4:]
    assert (read["name"], bash["name"]) == ("read", "bash") and "one" in read["result"][0]["text"] and bash["result"][0]["text"].startswith("key=\n")
    assert [s["signature"] for s in third["input"] if s["type"] == "thought"] == ["secret-0", "secret-1"]
    assert "3 steps, 300 tokens in (180 cached), 18 out, 12 thinking" in oma.err


def test_a_session_can_move_to_gemini(oma):
    (oma.dir / "a").write_text("one\n")
    reading = {"tools": [["read", {"path": "a"}]]}
    assert oma([reading, {"say": "ok"}], "go", **CLAUDE) == 0, oma.err
    assert oma([reading, {"say": "ok"}], "--resume", "-m", "flash-lite", "again", GEMINI_API_KEY="k") == 0, oma.err
    assert [s["type"] for s in oma.stub.seen[1]["input"]] == ["user_input", "function_call", "function_result", "model_output", "user_input", "thought", "function_call", "function_result"]
    assert "secret-0" not in json.dumps(oma.stub.seen[0])


VERTEX = {"OMA_MODEL": "vertex:gemini-3.5-flash-lite", "GOOGLE_ACCESS_TOKEN": "sk-test", "GOOGLE_CLOUD_PROJECT": "p"}


def test_google_cloud_uses_a_sign_in_that_tools_do_not_see(oma):
    assert oma([{"tools": [["bash", {"command": "echo token=$GOOGLE_ACCESS_TOKEN"}]]}, {"say": "Done."}], "go", **VERTEX) == 0, oma.err
    first, second = oma.stub.seen
    assert "stream_function_call_arguments" not in json.dumps(first["generation_config"] if "generation_config" in first else {})
    assert [s["type"] for s in second["input"]] == ["user_input", "thought", "function_call", "function_result"]
    assert second["input"][3]["result"][0]["text"].startswith("token=\n")
    # Whether Google takes reasoning signed on one side on the other is not known, so it stays where it was made.
    assert oma([{"say": "ok"}], "--resume", "-m", "flash-lite", "again", GEMINI_API_KEY="k") == 0, oma.err
    assert "secret-0" not in json.dumps(oma.stub.seen[0])


@pytest.mark.parametrize("missing,why", [({"GOOGLE_CLOUD_PROJECT": ""}, "GOOGLE_CLOUD_PROJECT"), ({"GOOGLE_CLOUD_LOCATION": "us-central1"}, "us-central1"), ({"GOOGLE_ACCESS_TOKEN": ""}, "gcloud auth application-default login")])
def test_google_cloud_says_what_is_missing(oma, missing, why):
    assert oma([], "go", **{**VERTEX, **missing}) == 1
    assert why in oma.err and "trying again" not in oma.err and not oma.stub.seen


both = pytest.mark.parametrize("keys", [GPT, CLAUDE, GEMINI, VERTEX], ids=["openai", "claude", "gemini", "vertex"])


@both
@pytest.mark.parametrize("bad", [{"status": 503}, {"end": "failed", "error": {"code": "server_error", "message": "x"}}, {"end": "nothing"}])
def test_a_direct_provider_tries_again(oma, bad, keys):
    assert oma([bad, {"say": "ok"}], "go", **keys) == 0, oma.err
    assert "trying again" in oma.err and len(oma.stub.seen) == 2


@both
@pytest.mark.parametrize("bad", [{"status": 400}, {"status": 401}, {"end": "failed", "error": {"code": "invalid_prompt", "message": "no"}}])
def test_a_direct_provider_does_not_repeat_a_hopeless_request(oma, bad, keys):
    assert oma([bad, {"say": "ok"}], "go", **keys) == 1
    assert len(oma.stub.seen) == 1
    assert "synthetic outage" in oma.err or "invalid_prompt: no" in oma.err


@both
def test_a_direct_provider_cut_off_reply_is_not_success(oma, keys):
    assert oma([{"say": "half", "end": "incomplete"}], "go", **keys) == 2


@both
def test_a_key_can_only_go_to_its_provider(oma, keys):
    assert oma([], "go", **{**keys, "OMA_OPENAI_URL": "https://example.com/v1", "OMA_CLAUDE_URL": "https://example.com/v1", "OMA_GEMINI_URL": "https://example.com/v1beta", "OMA_VERTEX_URL": "https://example.com"}) == 1
    assert "not in allowlist" in oma.err or "not allowed" in oma.err, oma.err


def test_openrouter_knows_the_app_and_sees_one_session(oma, tmp_path):
    real, log, fake = shutil.which("ailang"), tmp_path / "log", tmp_path / "ailang"
    fake.write_text(f'#!/bin/sh\necho "$OPENROUTER_SESSION_ID $*" >> "{log}"\nexec "{real}" "$@"\n')
    fake.chmod(0o755)
    assert oma([{"tools": [["bash", {"command": "true"}]]}, {"say": "ok"}], "hi", OMA_AILANG=str(fake)) == 0, oma.err
    calls = [l for l in log.read_text().splitlines() if "worker.ail" in l]
    main = next(l for l in log.read_text().splitlines() if "main.ail" in l)
    assert "--caps IO,FS,Env,Process,Stream,SharedMem,Clock,Net,Rand " in main and "--stream-allow-domains none.invalid " in main  # no way out to the network
    assert len(calls) == 2 and len({c.split()[0] for c in calls}) == 1 and calls[0].startswith("oma-")
    for part in ("--openrouter-referer https://github.com/sunholo-data/ohmyailang", "--openrouter-title Oh My AILANG", "--openrouter-categories cli-agent"):
        assert part in calls[0]


def test_folders_with_names_alike_keep_their_own_sessions(oma, tmp_path):
    one, two = tmp_path / "a" / "b-c", tmp_path / "a-b" / "c"
    for d in (one, two):
        d.mkdir(parents=True), (d / ".git").mkdir()
    for d, said in ((one, "FROM ONE"), (two, "FROM TWO")):
        oma.dir = d
        p = subprocess.run([OMA, "-m", "ollama:stub", said], cwd=d, env={"PATH": os.environ["PATH"], "AILANG_MCP_URL": "http://127.0.0.1:9/", "HOME": str(tmp_path / "home"), **stub_env(Stub([{"say": "ok"}]))}, capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
    assert len({s.parent for s in oma.sessions()}) == 1
    stub = Stub([{"say": "ok"}])
    assert subprocess.run([OMA, "--resume", "more"], cwd=one, env={"PATH": os.environ["PATH"], "AILANG_MCP_URL": "http://127.0.0.1:9/", "HOME": str(tmp_path / "home"), **stub_env(stub)}, capture_output=True).returncode == 0
    assert "FROM ONE" in json.dumps(stub.seen) and "FROM TWO" not in json.dumps(stub.seen)


def test_resume_skips_empty_sessions(oma):
    assert oma([{"say": "noted"}], "remember this") == 0, oma.err
    assert oma([], "/todo") == 0, oma.err
    assert len(oma.sessions()) == 2
    assert oma([{"say": "ok"}], "--resume", "again") == 0, oma.err
    assert [m["content"] for m in oma.stub.seen[0]["messages"] if m["role"] == "user"] == ["remember this", "again"]
    assert oma([], "/todo") == 0, oma.err
    p = oma.start([{"say": "fine"}], "--plain", "--resume")
    out, err = p.communicate("third\n", timeout=limit(60))
    assert p.returncode == 0 and out.strip() == "fine", err
    assert [m["content"] for m in oma.stub.seen[0]["messages"] if m["role"] == "user"] == ["remember this", "again", "third"]


def test_resume_ignores_sessions_without_a_message(oma):
    assert oma([], "/todo") == 0, oma.err
    empty, = oma.sessions()
    assert oma([], "--resume", "again") == 1 and "no session to resume" in oma.err and not oma.stub.seen
    p = oma.start([], "--plain", "--resume")
    _, err = p.communicate("again\n", timeout=limit(60))
    assert p.returncode == 1 and "no session to resume" in err and not oma.stub.seen
    assert oma([], "--session", str(empty), "/todo") == 0 and len(oma.sessions()) == 1
    assert oma([{"say": "ok"}], "--session", str(empty), "first") == 0 and len(oma.sessions()) == 1
    assert oma([{"say": "ok"}], "--resume", "second") == 0, oma.err
    assert [m["content"] for m in oma.stub.seen[0]["messages"] if m["role"] == "user"] == ["first", "second"]

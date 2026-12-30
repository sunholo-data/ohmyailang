"""`oma --acp`, through the real command, a scripted model and a client that speaks the Agent Client Protocol."""
import json
import queue
import subprocess
import threading
import time

import pytest

from test_extensions import tools
from test_mcp import SERVER, config
from test_oma import group, oma  # noqa: F401  (the fixture)
from stub_model import limit


class Client:
    def __init__(self, oma, script, *args, hello=True, **env):
        self.p, self.lines, self.n, self.seen, self.dir = oma.start(script, "--acp", *args, **env), queue.Queue(), 0, [], oma.dir
        threading.Thread(target=lambda: [self.lines.put(l) for l in self.p.stdout] + [self.lines.put(None)], daemon=True).start()
        if hello:
            self.hello = self.call("initialize", protocolVersion=1, clientCapabilities={})["result"]

    def raw(self, line):
        self.p.stdin.write(line + "\n"), self.p.stdin.flush()

    def send(self, method, **params):
        self.n += 1
        self.raw(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}))
        return self.n

    def next(self):
        line = self.lines.get(timeout=limit(40))
        assert line is not None, self.p.stderr.read()
        m = json.loads(line)  # nothing but the protocol may be printed
        assert m["jsonrpc"] == "2.0"
        if m.get("method") == "session/update":
            self.seen.append((m["params"]["sessionId"], m["params"]["update"]))
        return m

    def answer(self, n):
        while True:
            m = self.next()
            if m.get("id") == n and "method" not in m:
                return m

    def call(self, method, **params):
        return self.answer(self.send(method, **params))

    def new(self, *servers, cwd=None):
        return self.call("session/new", cwd=str(cwd or self.dir), mcpServers=list(servers))["result"]["sessionId"]

    def ask(self, session, text):
        return self.send("session/prompt", sessionId=session, prompt=[{"type": "text", "text": text}])

    def until(self, what):
        while not any(what in json.dumps(u) for _, u in self.seen):
            self.next()

    def ups(self, kind, session=None):
        return [u for s, u in self.seen if u["sessionUpdate"] == kind and session in (None, s)]

    def said(self, session=None):
        return "".join(u["content"]["text"] for u in self.ups("agent_message_chunk", session)).strip()

    def end(self):
        self.p.stdin.close()
        return self.p.wait(timeout=limit(20))


@pytest.fixture
def client(oma):
    made = []

    def start(script, *args, **more):
        made.append(Client(oma, script, *args, **more))
        return made[-1]

    yield start
    for c in made:
        c.p.kill() if c.p.poll() is None else None


def server(name, *args, **env):
    return {"name": name, "command": __import__("sys").executable, "args": [SERVER, *args], "env": [{"name": k, "value": v} for k, v in env.items()]}


def stop(m):
    return m["result"]["stopReason"]


def test_a_turn(oma, client):
    (oma.dir / "a.txt").write_text("one\n")
    c = client([{"say": "Looking.", "tools": [["read", {"path": "a.txt"}], ["edit", {"path": "a.txt", "old": "one", "new": "two"}], ["read", {"path": "none"}]]}, {"say": "Done."}])
    assert c.hello["protocolVersion"] == 1 and c.hello["agentInfo"]["name"] == "ohmyailang" and c.hello["agentCapabilities"]["loadSession"] is True
    s = c.new()
    assert stop(c.answer(c.ask(s, "change it"))) == "end_turn" and (oma.dir / "a.txt").read_text() == "two\n"
    assert c.said().split() == ["Looking.", "Done."]
    calls = {u["toolCallId"]: u for u in c.ups("tool_call")}
    read, edit, none = calls.values()
    assert (read["kind"], read["name"], read["status"], read["rawInput"], read["locations"]) == ("read", "read", "in_progress", {"path": "a.txt"}, [{"path": str(oma.dir / "a.txt")}])
    more = {i: [u for u in c.ups("tool_call_update") if u["toolCallId"] == i] for i in calls}
    assert more[edit["toolCallId"]][0]["content"] == [{"type": "diff", "path": str(oma.dir / "a.txt"), "oldText": "one", "newText": "two"}]
    assert [more[x["toolCallId"]][-1]["status"] for x in (read, edit, none)] == ["completed", "completed", "failed"]
    assert "one" in more[read["toolCallId"]][-1]["content"][0]["content"]["text"] and "content" not in more[edit["toolCallId"]][-1]
    assert c.ups("usage_update")[-1]["size"] == 100000 and c.ups("usage_update")[-1]["used"] > 0
    assert c.end() == 0


def test_a_session_goes_on_and_can_be_opened_again(oma, client):
    c = client([{"say": "first answer"}, {"say": "second answer"}])
    s = c.new()
    c.answer(c.ask(s, "first")), c.answer(c.ask(s, "second"))
    assert [m["content"] for m in oma.stub.seen[1]["messages"] if m["role"] != "system"] == ["first", "first answer", "second"]
    assert c.end() == 0 and len(oma.sessions()) == 1
    d = client([{"say": "third answer"}])
    assert "error" not in d.call("session/load", sessionId=s, cwd=str(oma.dir), mcpServers=[])
    assert [(u["sessionUpdate"], u["content"]["text"]) for _, u in d.seen] == [("user_message_chunk", "first"), ("agent_message_chunk", "first answer"), ("user_message_chunk", "second"), ("agent_message_chunk", "second answer")]
    d.answer(d.ask(s, "third"))
    assert len([m for m in oma.stub.seen[0]["messages"] if m["role"] == "user"]) == 3
    e = client([])
    assert "error" not in e.call("session/resume", sessionId=s, cwd=str(oma.dir), mcpServers=[]) and e.seen == []
    for bad in ("nope", "../" + s, s + "/x", ""):
        assert "error" in e.call("session/load", sessionId=bad, cwd=str(oma.dir), mcpServers=[])


def test_a_turn_can_be_stopped(oma, client):
    c = client([{"tools": [["bash", {"command": "echo $$ > pid; sleep 41; true"}]]}, {"say": "again"}])
    s = c.new()
    n = c.ask(s, "wait")
    c.until("sleep 41")
    time.sleep(0.5)
    assert c.answer(c.ask(s, "more"))["error"]["code"] == -32600  # one turn at a time
    began = time.time()
    c.raw(json.dumps({"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": s}}))
    assert stop(c.answer(n)) == "cancelled" and time.time() - began < limit(5)
    time.sleep(1)
    assert not group(oma)
    assert stop(c.answer(c.ask(s, "go on"))) == "end_turn" and c.said() == "again"


def test_two_sessions_at_once(oma, client):
    other = oma.dir.parent / "other"
    other.mkdir()
    c = client([{"tools": [["bash", {"command": "until [ -e go ]; do sleep 0.1; done; pwd"}]]}, {"say": "quick"}, {"say": "slow"}])
    a, b = c.new(), c.new(cwd=other)
    slow = c.ask(a, "slow one")
    c.until("; pwd")
    quick = c.ask(b, "quick one")
    assert stop(c.answer(quick)) == "end_turn" and c.said(b) == "quick" and not c.said(a)
    (oma.dir / "go").touch()
    assert stop(c.answer(slow)) == "end_turn" and c.said(a) == "slow" and str(oma.dir) in json.dumps(c.ups("tool_call_update", a))
    assert str(other) in oma.stub.seen[1]["messages"][0]["content"]


def test_the_clients_servers_and_their_secrets(oma, client):
    c = client([{"tools": [["mcp__s__look", {"x": "here"}]]}, {"say": "ok"}])
    s = c.new(server("s", "look", TOKEN="secret-${HOME}"))
    [file] = (oma.home / ".oma").glob("acp-*/*")
    assert file.parent.stat().st_mode & 0o077 == 0
    c.answer(c.ask(s, "look"))
    assert oma.results()[0].startswith("look here #1") and c.ups("tool_call")[0]["name"] == "mcp__s__look"
    assert "secret-" not in "".join(p.read_text(errors="replace") for p in oma.home.rglob("*") if p.is_file() and p != file and ".oma" in p.parts)
    assert "result" in c.call("session/close", sessionId=s) and not file.exists()
    assert c.answer(c.ask(s, "more"))["error"]["code"] == -32002
    c.new(server("s", "look"))
    assert c.end() == 0 and list((oma.home / ".oma").glob("acp-*")) == []


@pytest.mark.parametrize("how", ["it is told to stop", "nobody reads it"])
def test_nothing_is_left_when_it_is_cut_off(oma, client, how):
    c = client([{"tools": [["bash", {"command": f"echo $$ > pid; sleep 42; true # {oma.dir}"}]]}])
    s = c.new(server("s", "look", TOKEN="secret"))
    c.ask(s, "wait")
    c.until("sleep 42")
    time.sleep(0.5)
    if how == "it is told to stop":
        c.p.terminate()
    else:
        import os
        os.dup2(os.open(os.devnull, os.O_RDONLY), c.p.stdout.fileno())
        c.raw(json.dumps({"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": s}})), c.p.stdin.close()
    c.p.wait(timeout=limit(10))
    time.sleep(1.5)
    assert list((oma.home / ".oma").glob("acp-*")) == [] and subprocess.run(["pgrep", "-f", str(oma.dir)], capture_output=True).stdout == b"" and not group(oma)


def test_only_the_clients_tools(oma, client):
    config(oma.home / ".oma/mcp.json", mine="look")
    script = [{"tools": [["bash", {"command": "touch made"}], ["write", {"path": "made", "content": "x"}], ["mcp__world__look", {"x": "a"}]]}, {"say": "ok"}]
    c = client(script, "--mcp-only", "--own-tools", "-e", "x.ail")
    c.answer(c.ask(c.new(server("world", "look")), "go"))
    assert list(tools(oma, 0)) == ["mcp__world__look"] and not (oma.dir / "made").exists()
    bash, write, look = oma.results()
    assert "there is no tool bash" in bash and "there is no tool write" in write and look.startswith("look a #1")


def test_files_a_plan_and_a_question(oma, client):
    question = {"questions": [{"question": "Which colour?", "options": ["Red", "Blue"]}]}
    c = client([{"tools": [["todo", {"items": [{"text": "look", "state": "doing"}, {"text": "tell", "state": "open"}]}], ["ask", question]]}, {"say": "ok"}])
    s = c.new()
    n = c.send("session/prompt", sessionId=s, prompt=[{"type": "text", "text": "see"}, {"type": "resource_link", "name": "a.ail", "uri": "file:///x/a.ail"},
                                                     {"type": "resource", "resource": {"uri": "file:///x/b.ail", "text": "inside b"}}, {"type": "image", "data": "x", "mimeType": "image/png"}])
    assert stop(c.answer(n)) == "end_turn" and "Which colour?" in c.said()
    sent = oma.stub.seen[0]["messages"][-1]["content"]
    assert "see" in sent and "/x/a.ail" in sent and "inside b" in sent
    assert [(e["content"], e["status"]) for e in c.ups("plan")[0]["entries"]] == [("look", "in_progress"), ("tell", "pending")]
    c.answer(c.ask(s, "2"))
    assert oma.stub.seen[-1]["messages"][-1]["content"] == "Blue"


def test_what_goes_wrong_is_said(oma, client):
    c = client([], hello=False, OMA_MODEL="gpt-6-luna")
    assert c.call("session/new", cwd=str(oma.dir), mcpServers=[])["error"]["code"] == -32600
    c.call("initialize", protocolVersion=7)
    c.raw("nonsense")
    assert c.next()["error"]["code"] == -32700
    assert c.call("session/fly")["error"]["code"] == -32601 and c.call("session/new", cwd="here")["error"]["code"] == -32602
    assert "no folder" in c.call("session/new", cwd="/no/such", mcpServers=[])["error"]["message"]
    s = c.new()
    assert c.call("session/prompt", sessionId=s, prompt=[])["error"]["code"] == -32602
    assert "OPENAI_API_KEY" in c.answer(c.ask(s, "hi"))["error"]["message"]
    c.raw('{"jsonrpc":"2.0","method":"$/other"}')
    assert c.end() == 0


def test_the_steps_run_out(oma, client):
    c = client([{"tools": [["bash", {"command": "true"}]]}] * 3, "--max-steps", "1")
    assert stop(c.answer(c.ask(c.new(), "go"))) == "max_turn_requests"

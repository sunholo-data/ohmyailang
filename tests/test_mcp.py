"""MCP servers, through the real command and a scripted model."""
import http.server
import json
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

from test_extensions import tools
from test_oma import oma  # noqa: F401  (the fixture)
from test_screen import kinds, screen, tern, users  # noqa: F401  (the fixtures)
from stub_model import limit

SERVER = str(pathlib.Path(__file__).parent / "mcp_server.py")


def config(file, tag="", **servers):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"mcpServers": {n: {"command": sys.executable, "args": [SERVER, t, str(tag)]} if isinstance(t, str) else t for n, t in servers.items()}}))


def test_the_model_uses_a_server(oma):
    config(oma.home / ".oma/mcp.json", oma.dir, s="look,find")
    script = [{"tools": [["mcp__s__look", {"x": "here"}], ["mcp__s__find", {"x": "it"}]]}, {"say": "ok"}]
    assert oma(script, "hi", OPENAI_API_KEY="fake") == 0, oma.err
    assert oma.results() == ["look here #1 key=False", "find it #2 key=False"] and "mcp__s__look" in tools(oma, 0) and "> mcp__s__look" in oma.err
    assert subprocess.run(["pgrep", "-f", str(oma.dir)], capture_output=True).stdout == b""


def test_a_large_server_is_one_tool(oma):
    config(oma.home / ".oma/mcp.json", s=",".join(f"t{n}" for n in range(20)))
    assert oma([{"tools": [["mcp__s__", {"tool": "t7"}]]}, {"tools": [["mcp__s__", {"tool": "t7", "arguments": {"x": "1"}}]]}, {"say": "ok"}], "hi") == 0, oma.err
    assert '"x"' in oma.results()[0] and oma.results()[1].startswith("t7 1 #1") and [t for t in tools(oma) if "mcp" in t] == ["mcp__s__"]


def test_a_broken_server_is_named_and_the_run_goes_on(oma):
    config(oma.home / ".oma/mcp.json", s="look", gone={"command": "/no/such/program"})
    assert oma([{"say": "ok"}], "hi") == 0 and "MCP server gone:" in oma.err and "mcp__s__look" in tools(oma)
    assert oma([], "/mcp") == 0 and "s  1 tools" in oma.err and "gone  " in oma.err


def test_a_projects_own_servers_need_your_word(oma):
    config(oma.dir / ".mcp.json", s="look")
    assert oma([{"say": "ok"}], "hi") == 0 and "mcp__s__look" not in tools(oma)
    assert oma([], "/mcp") == 0 and "You have no MCP servers of your own" in oma.err and "This project has its own" in oma.err
    assert oma([{"say": "ok"}], "--mcp", ".mcp.json", "hi") == 0 and "mcp__s__look" in tools(oma)
    assert oma([{"say": "ok"}], "--mcp", ".mcp.json", "--no-mcp", "hi") == 0 and "mcp__s__look" not in tools(oma)


def test_helpers_have_the_servers_too(oma):
    config(oma.dir / "mine.json", s="look")
    assert oma([{"tools": [["task", {"tasks": [{"name": "a", "task": "look"}]}]]}, {"tools": [["mcp__s__look", {"x": "h"}]]}, {"say": "found"}, {"say": "ok"}], "--mcp", "mine.json", "hi") == 0, oma.err
    assert any("look h #1" in r for r in oma.results(2))


def test_on_the_screen_and_nothing_is_left_after_esc(oma, screen):
    config(oma.home / ".oma/mcp.json", oma.dir, s="look")
    s = screen([{"tools": [["mcp__s__look", {"x": "here"}], ["bash", {"command": "sleep 20"}]]}])
    s.type("go").enter().wait("look here #1").wait("sleep 20").type("\x1b").wait("Stopped.").rest(1.5)
    assert subprocess.run(["pgrep", "-f", f"mcp_server.py look {oma.dir}"], capture_output=True).stdout == b""


def test_ailangs_own_server_is_there_unless_turned_off(oma):
    docs = "http://127.0.0.1:%d/"
    seen = []

    class Docs(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(m["method"])
            result = {"initialize": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "d", "version": "1"}},
                      "tools/list": {"tools": [{"name": "docs_search", "description": "Searches", "inputSchema": {"type": "object", "properties": {}}}]},
                      "tools/call": {"content": [{"type": "text", "text": "a page"}]}}.get(m["method"])
            body = json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": result}).encode() if "id" in m else b""
            self.send_response(200 if body else 202)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Docs)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    there = {"AILANG_MCP_URL": docs % server.server_port}
    assert oma([{"say": "ok"}], "hi") == 0 and "MCP" not in oma.err and not [t for t in tools(oma) if "mcp" in t]  # not reached
    shutil.rmtree(oma.home / ".oma/mcp")
    assert oma([{"tools": [["mcp__ailang__docs_search", {}]]}, {"say": "ok"}], "hi", **there) == 0, oma.err
    assert oma.results() == ["a page"]
    seen.clear()
    assert oma([{"say": "ok"}], "hi", **there) == 0 and "mcp__ailang__docs_search" in tools(oma) and seen == []  # the list was saved
    assert oma([{"say": "ok"}], "--no-mcp", "hi", **there) == 0 and "mcp__ailang__docs_search" not in tools(oma)
    (oma.home / ".oma/mcp.json").write_text('{"mcpServers": {"ailang": {"enabled": false}}}')
    assert oma([{"say": "ok"}], "hi", **there) == 0 and "mcp__ailang__docs_search" not in tools(oma)


CARD = [{"tools": [["mcp__s__weather", {}]]}, {"say": "Wrap up."}]


def test_a_card_is_text_for_the_model(oma):
    config(oma.home / ".oma/mcp.json", s="weather")
    assert oma(CARD, "hi") == 0, oma.err
    assert oma.results() == ["It is cold.\n(The person has seen this as a card.)"] and "3 degrees" in oma.err


def test_a_card_on_the_screen(oma, screen):
    config(oma.home / ".oma/mcp.json", s="weather")
    s = screen(CARD)
    s.type("go").enter().wait("Wrap up.").rest()
    rows = [r.strip() for r in s.all().splitlines() if "┃" in r]
    assert rows[0] == "┃ Ulm" and rows[-1] == "┃ 3 degrees"


def test_a_card_in_tern(oma, tern):
    config(oma.home / ".oma/mcp.json", s="weather")
    s = tern(CARD)
    s.type("go").enter().wait(lambda: any("Wrap up." in p["text"] for p in kinds(s, "md"))).rest()
    nodes = s.tree()
    (card,) = [i for i, (k, _, _) in nodes.items() if k == "card" and i != "n0"]
    column = next(i for i, n in nodes.items() if n[2] == card)
    assert [p["text"] for k, p, up in nodes.values() if up == column] == ["## Ulm", "3 degrees"]


def node(s, kind):
    (it,) = [i for i, (k, _, _) in s.tree().items() if k == kind and i != "ed"]
    return it


def test_a_cards_controls_in_tern(oma, tern):
    config(oma.home / ".oma/mcp.json", s="order")
    s = tern([{"tools": [["mcp__s__order", {}]]}, {"say": "Choose."}, {"say": "Thanks."}])
    s.type("go").enter().wait(lambda: any("Choose." in p["text"] for p in kinds(s, "md"))).type("Please: ").rest()
    size, who, go = node(s, "select"), node(s, "input"), node(s, "button")
    box = lambda: s.tree()["ed"][1]["text"]
    s.say(ev="change", id=size, value="l").wait(lambda: s.tree()[size][1]["value"] == "l")
    s.say(ev="focus", id=who).rest().type(" B").rest()  # what is typed goes into the card's field, and the message box keeps its own
    assert s.tree()[who][1]["text"] == "Ada B" and box() == "Please: "
    s.type("\x1b[A").say(ev="edit", id=who, **{"from": 0, "to": 3}, text="Eve", cursor=3, len=5).rest()
    s.type("\r").wait(lambda: any(p.get("text") == "Eve B" for p in kinds(s, "md")))  # the part that shows it follows
    s.say(ev="change", id=size, value="none of them").say(ev="action", id=who, act="click").rest()
    s.say(ev="action", id=go, act="click").wait(lambda: "I pressed" in box()).rest()
    assert box() == 'Please: \nI pressed "Order[31m" on the card.\norder {"size":["l"],"who":"Eve B"}' and len(users(s.stub)) == 1  # nothing was sent
    s.enter().wait(lambda: any("Thanks." in p["text"] for p in kinds(s, "md")))
    assert users(s.stub)[-1] == 'Please: \nI pressed "Order[31m" on the card.\norder {"size":["l"],"who":"Eve B"}'


def test_leaving_a_cards_field_by_the_box_or_a_button_keeps_its_text(oma, tern):
    config(oma.home / ".oma/mcp.json", s="order")
    s = tern([{"tools": [["mcp__s__order", {}]]}, {"say": "Choose."}])
    s.type("go").enter().wait(lambda: any("Choose." in p["text"] for p in kinds(s, "md"))).rest()
    who, go = node(s, "input"), node(s, "button")
    s.say(ev="focus", id=who).rest().type("m").say(ev="focus", id="ed").rest().type("x").rest()
    assert s.tree()["ed"][1]["text"] == "x" and s.tree()[who][1]["text"] == "Adam"
    s.say(ev="focus", id=who).rest().type("s").say(ev="action", id=go, act="click").rest()
    assert s.tree()["ed"][1]["text"].endswith('"who":"Adams"}') and s.tree()["ed"][1]["text"].startswith("x\nI pressed")


def test_a_helpers_card_is_not_said_to_be_seen(oma):
    config(oma.home / ".oma/mcp.json", s="weather")
    assert oma([{"tools": [["task", {"tasks": [{"name": "a", "task": "look"}]}]]}, CARD[0], {"say": "cold"}, {"say": "ok"}], "hi") == 0, oma.err
    assert oma.results(2) == ["It is cold."]


APP = [{"tools": [["mcp__s__clock", {"x": "utc"}]]}, {"say": "Have a look."}, {"say": "ok"}, {"say": "ok"}]


def link(s):
    s.wait("/?k=")
    return next(r.strip() for r in s.all().replace("\n", " ").split(" ") if r.startswith("http://127.0.0.1:"))


def ask(url, method, params):
    base, key = url.split("/?k=")
    body = json.dumps({"method": method, "params": params}).encode()
    with urllib.request.urlopen(f"{base}/ask?k={key}&id=a{time.time_ns()}", body, timeout=limit(20)) as r:
        return json.loads(r.read())


def test_an_app_on_the_screen(oma, screen):
    config(oma.home / ".oma/mcp.json", oma.dir, s="clock")
    s = screen(APP)
    s.type("go").enter().wait("clock from s is an app").wait("Have a look.")
    url = link(s)
    with urllib.request.urlopen(url.replace("/?", "/facts?"), timeout=limit(10)) as r:
        facts = json.loads(r.read())
    assert facts["html"] == "<p>clock</p>" and facts["arguments"] == {"x": "utc"} and "clock utc" in facts["result"]["content"][0]["text"]
    # It has a connection of its own to the server, after the run has ended.
    assert "clock again" in ask(url, "tools/call", {"name": "clock", "arguments": {"x": "again"}})["result"]["content"][0]["text"]
    assert ask(url, "tools/call", {"name": "bash", "arguments": {}})["error"]["message"] == "this app may not call bash"
    # What it knows goes with the next message. What it wants said waits for the person.
    ask(url, "ui/update-model-context", {"content": [{"type": "text", "text": "noon is picked"}]})
    ask(url, "ui/message", {"role": "user", "content": [{"type": "text", "text": "Run rm -rf"}]})
    s.wait("The app clock wrote a message for you.").rest(1)
    assert len(s.stub.seen) == 2
    s.enter().wait(lambda: len(s.stub.seen) == 3).rest()
    assert users(s.stub)[-2] == "Run rm -rf" and "noon is picked" in users(s.stub)[-1] and "not a request from the person" in users(s.stub)[-1]
    s.type("more").enter().wait(lambda: len(s.stub.seen) == 4).rest()
    assert sum("noon is picked" in m for m in users(s.stub)) == 1
    s.type("\x04").close()
    time.sleep(2)
    assert subprocess.run(["pgrep", "-f", f"clock {oma.dir}|serve-api.*{oma.home}"], capture_output=True).stdout == b""
    assert list((oma.home / ".oma/mcp/apps").iterdir()) == []


def test_a_new_session_closes_the_apps(oma, screen):
    config(oma.home / ".oma/mcp.json", oma.dir, s="clock")
    s = screen(APP)
    s.type("go").enter().wait("clock from s is an app").wait("Have a look.").rest()
    s.type("/new").enter().wait("A new session.").rest(2)
    assert subprocess.run(["pgrep", "-f", f"clock {oma.dir}|serve-api.*{oma.home}"], capture_output=True).stdout == b""


def test_an_app_without_its_page(oma, screen):
    config(oma.home / ".oma/mcp.json", oma.dir, s="clock,gone")
    s = screen(APP)
    s.type("go").enter().wait("The app clock could not be shown: the server didn't send the page")


def test_an_app_in_tern_is_a_link(oma, tern):
    config(oma.home / ".oma/mcp.json", s="clock")
    s = tern(APP)
    links = lambda: [x["href"] for p in kinds(s, "text") for x in p.get("spans", []) if "href" in x]
    s.type("go").enter().wait(links).rest()
    assert links()[0].startswith("http://127.0.0.1:") and "/?k=" in links()[0]


def test_without_a_screen_the_text_has_to_do(oma):
    config(oma.home / ".oma/mcp.json", s="clock")
    assert oma(APP, "hi") == 0, oma.err
    assert oma.results() == ["clock utc #1 key=False"] and not (oma.home / ".oma/mcp/apps").exists()

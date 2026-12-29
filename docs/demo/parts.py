"""Records what each harness package does, for packages.html: the real programs, answered by a scripted model, so it costs nothing.

    uvx --with pyte python docs/demo/parts.py              writes docs/demo/parts.js
    uvx --with pyte python docs/demo/parts.py undo todo    makes only these again
"""
import concurrent.futures
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

from record import CART, ROOT, TOOL, Look, Stub, Take, helpers, home_in, paced, web  # first: it finds the folder with the tests
import stub_model
from login_service import serve

OUT = pathlib.Path(__file__).parent / "parts.js"
OMA = str(ROOT / "bin/oma")
COLUMNS, ROWS = 72, 18
SHOP = {"cart.py": CART}


class Chat:
    """A person at `oma`. What happens before `show` is not in the recording."""

    def __init__(self, tmp, script, args=(), files=SHOP, before=None, command=None, rows=ROWS, **env):
        self.home = home_in(tmp)
        self.work = self.home / "cart"
        self.work.mkdir()
        for name, text in files.items():
            (self.work / name).write_text(text)
        if before:
            before(self)
        self.stub = Stub((lambda r: paced(script(r))) if callable(script) else [paced(t) for t in script])
        self.look = Look()
        self.take = Take(self.look, self.home, self.work, command or [OMA, *args], COLUMNS, rows,
                         **{"OMA_MODEL": "gpt-6-luna", "OPENAI_API_KEY": "fake", "OMA_OPENAI_URL": self.stub.url + "/v1", **env})
        if not command:
            self.take.run(60, lambda s: "Tab changes" in s)
            self.take.run(1)
        self.take.cut()

    def line(self, text, wait=1.2, until=None, pace=0.045):
        self.take.type(text, pace)
        os.write(self.take.fd, b"\r")
        self.take.run(0.3)
        self.take.run(wait if not until else 30, until)
        return self

    def ask(self, text):
        """Says something to the model, and waits for the end of its turn."""
        self.line(text, until=lambda s: "Esc stops" in s)
        self.take.run(40, lambda s: "Esc stops" not in s)
        self.take.run(1)
        return self

    def rest(self, seconds):
        self.take.run(seconds)
        return self

    def done(self):
        last = self.take.now()
        return {"columns": COLUMNS, "rows": self.take.rows, "frames": self.take.end(), "styles": self.look.styles, "text": self.look.rows}, last


def coding_tools(tmp):
    test = 'from cart import total\n\nassert total([]) == 0\nprint("1 passed")\n'
    return Chat(tmp, [
        {"tools": [["grep", {"pattern": "def ", "path": "."}]]},
        {"tools": [["read", {"path": "cart.py"}]]},
        {"tools": [["edit", {"path": "cart.py", "old": 't += i["price"]', "new": 't += i["price"] * i["count"]'}]]},
        {"tools": [["write", {"path": "test_cart.py", "content": test}]]},
        {"tools": [["bash", {"command": "python3 test_cart.py"}]]},
        {"say": "Fixed, and there is a test for the empty cart.\n"},
    ]).ask("Fix the total, and test an empty cart.").done()


def extensions(tmp):
    path = str(pathlib.Path(tmp).resolve() / "home/.oma/extensions/todos.ail")
    return Chat(tmp, [
        {"tools": [["write", {"path": path, "content": TOOL.replace("string! {EFFECT}", "string")}]]},
        {"tools": [["write", {"path": path, "content": TOOL.replace("string! {EFFECT}", "string ! {FS}")}]]},
        {"tools": [["count_todos", {"path": "api.py"}]]},
        {"say": "`api.py` has 2. The compiler refused my first version: its type didn't say that it reads files.\n"},
    ], files={"api.py": "# TODO: retry\n# TODO: log\nx = 1\n"}).ask("Write a tool that counts TODOs, and try it.").done()


def subagents(tmp):
    return Chat(tmp, helpers(None, pathlib.Path(tempfile.mkdtemp(dir=tmp)))[1], files={f"{n}.py": f"def {n}():\n    pass\n" for n in ("api", "cart", "mail")}).ask("Use helpers to look at all three modules.").done()


def background_jobs(tmp):
    c = Chat(tmp, [
        {"tools": [["background", {"do": "start", "name": "tests", "command": "sh tests.sh"}]]},
        {"say": "The tests are running. Ask me something else meanwhile.\n"},
        {"say": "It adds up the prices, but it ignores the count.\n"},
        {"say": "**The tests have ended: 41 passed, 1 failed.** `test_refund` expects a negative total.\n"},
    ], files={**SHOP, "tests.sh": "sleep 13\necho 41 passed, 1 failed: test_refund\nexit 1\n"})
    c.ask("Run the long tests in the background.").ask("What does total do?")
    c.take.run(60, lambda s: "test_refund expects" in s)
    return c.rest(1.5).done()


def sessions(tmp):
    c = Chat(tmp, [
        {"say": "Noted: prices are in **cents**.\n"},
        {"say": "In cents, as you told me before.\n"},
    ], command=["/bin/sh"], PS1="$ ", PATH=f"{ROOT}/bin:{os.environ['PATH']}")
    ready = lambda s: "0 in, 0 out" in s or "100 in, 10 out" in s
    c.rest(0.5).line("oma", until=ready).ask("Remember: prices are in cents.")
    c.take.type("/quit")
    os.write(c.take.fd, b"\r")
    c.rest(2).line("clear", 0.3, pace=0.01).line("oma --resume", until=ready).rest(1)
    return c.ask("How do we store prices?").done()


def undo(tmp):
    c = Chat(tmp, [
        {"tools": [["edit", {"path": "cart.py", "old": 't += i["price"]', "new": 't += i["price"] * i["count"]'}], ["write", {"path": "notes.md", "content": "Totals count items now.\n"}]]},
        {"say": "Changed `cart.py`, and wrote `notes.md`.\n"},
    ])
    return c.ask("Fix the total, and write it down.").line("/undo", 2.5).line("/redo", 2.5).done()


def web_pages(tmp):
    ask, script = web(None, None)
    return Chat(tmp, script).ask(ask).done()


def server_file(c, servers):
    f = c.home / ".oma/mcp.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"mcpServers": {"ailang": {"enabled": False}, **servers}}))


def mcp_servers(tmp):
    return Chat(tmp, [
        {"tools": [["mcp__town__weather", {}]]},
        {"say": "It is **3 degrees** in Ulm. Take a coat.\n"},
    ], before=lambda c: server_file(c, {"town": {"command": sys.executable, "args": [str(ROOT / "tests/mcp_server.py"), "weather"]}})).line("/mcp", 3).ask("How cold is it in Ulm?").done()


def mcp_login(tmp):
    service = serve()
    browser = pathlib.Path(tmp) / "browser"
    browser.write_text(f"#!{sys.executable}\nimport sys, time, urllib.request\ntime.sleep(3)\nurllib.request.urlopen(sys.argv[1]).read()\n")
    browser.chmod(0o755)
    c = Chat(tmp, [], before=lambda c: server_file(c, {"work": {"url": service.url}}), BROWSER=str(browser))
    return c.line("/mcp", 2.5).line("/login work", until=lambda s: "Signed in to" in s).rest(1).line("/mcp", 2, until=lambda s: "Esc stops" not in s and "1 tools" in s).rest(2).done()


def skills(tmp):
    def before(c):
        for name, about, text in (("release-notes", "Write release notes", "Group the changes under Added and Fixed.\nOne line each. Say what a user notices."), ("review", "Review a change", "Look for bugs first.")):
            (c.home / ".oma/skills" / name).mkdir(parents=True)
            (c.home / ".oma/skills" / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {about}\n---\n{text}\n")
    return Chat(tmp, [
        {"tools": [["skill", {"name": "release-notes"}]]},
        {"say": "**Fixed**\n\n- Three of an item now cost three times as much.\n"},
    ], before=before).line("/skills", 2.5).ask("Write the release notes for the cart fix.").done()


def todo(tmp):
    steps = ["Find where the total is made", "Multiply by the count", "Run the check"]
    plan = lambda n: ["todo", {"items": [{"text": t, "state": "done" if i < n else "doing" if i == n else "open"} for i, t in enumerate(steps)]}]
    return Chat(tmp, [
        {"tools": [plan(0)]}, {"tools": [["grep", {"pattern": "price", "path": "cart.py"}]]}, {"tools": [plan(1)]},
        {"tools": [["edit", {"path": "cart.py", "old": 't += i["price"]', "new": 't += i["price"] * i["count"]'}]]},
        {"tools": [plan(2)]}, {"tools": [["bash", {"command": "python3 cart.py"}]]}, {"tools": [plan(3)]}, {"say": "All three steps are done.\n"},
    ]).ask("Fix the total, step by step.").done()


def questions(tmp):
    return Chat(tmp, [
        {"tools": [["ask", {"questions": [{"question": "Where should carts be kept?", "options": ["SQLite: one file, nothing to run", "Redis: fast, but one more server"]}]}]]},
        {"say": "SQLite it is. Carts will be in `carts.db`.\n"},
    ]).ask("Keep the carts when the shop restarts.").rest(1).ask("1").done()


def model_choice(tmp):
    def before(c):
        (c.home / ".oma").mkdir()
        (c.home / ".oma/models").write_text("model deep gpt-6-luna high\nmodel local ollama:my-model\n")
    c = Chat(tmp, [{"say": "I am `gpt-6-luna` now, and I think harder.\n"}], before=before, ANTHROPIC_API_KEY="fake", OMA_MODEL="claude-haiku-5-5")
    return c.line("/model", 3).line("/model deep", 2).ask("Which model are you?").done()


def terminal_ui(tmp):
    return Chat(tmp, [{"say": """## What to test

1. An **empty** cart costs nothing
2. Three of an item cost *three times* as much

| case | price | total |
|---|--:|--:|
| empty | | 0 |
| 3 × tea | 2.00 | 6.00 |

```python
assert total([]) == 0
```
"""}], rows=22).ask("What should I test in the cart?").done()


def new_harness(tmp):
    c = Chat(tmp, [], command=["/bin/sh"], PS1="$ ", PATH=f"{ROOT}/bin:{os.environ['PATH']}", rows=22)
    c.rest(0.5).line("oma new-harness", until=lambda s: "What is it called?" in s).rest(1)
    for answer in ("tidy", "You tidy folders.", "n", "n", "y", "y", "y", "y", "y"):
        c.line(answer, 0.5)
    c.take.run(100, lambda s: "./tidy/tidy" in s)
    return c.rest(1).line("wc -l tidy/*.ail", 1).done()


def compaction(tmp):
    """Not a recording: how much of the conversation went to the model in each request, by kind, in tokens."""
    home = home_in(tmp)
    work = home / "cart"
    work.mkdir()
    sizes = [900, 2200, 1500, 2600, 1200, 1900, 2400, 1100, 2000, 1600, 2300, 1300, 2100, 1700, 2500, 1400]
    for i, n in enumerate(sizes):
        (work / f"part{i}.py").write_text("".join(f"value_{i}_{k} = {k}\n" for k in range(n // 6)))
    LIMIT, seen = 16000, []
    size = lambda x: len(json.dumps(x)) // 4

    def model(r):
        kinds = []
        for x in r["input"]:
            text = json.dumps(x)
            kind = "result" if x.get("type") == "function_call_output" else "person" if x.get("role") == "user" else "rules" if x.get("role") in ("system", "developer") else "model"
            if kind == "result" and size(x) < 120:
                kind = "note"
            kinds.append([kind, size(x)])
        kinds.insert(0, ["rules", size([r["tools"], r.get("instructions", "")])])
        total, last = sum(n for _, n in kinds), json.dumps(r["input"][-1])
        seen.append(kinds)
        reads = sum(1 for x in r["input"] if x.get("type") == "function_call")
        if "old tool results will be left out" in last:
            return {"in": total, "say": "Notes: every part so far holds only numbered values, and none is wrong. " * 4}
        if reads < len(sizes):
            return {"in": total, "tools": [["read", {"path": f"part{reads}.py"}]]}
        return {"in": total, "say": "All parts are fine."}
    stub = Stub(model)
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "AILANG_MCP_URL": "http://127.0.0.1:9/", "OMA_MODEL": "gpt-6-luna", "OPENAI_API_KEY": "fake", "OMA_OPENAI_URL": stub.url + "/v1"}
    p = subprocess.run([OMA, "--context", str(LIMIT), "Check every part."], cwd=work, env=env, capture_output=True, text=True, timeout=170, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr
    said = [x for x in p.stderr.splitlines() if not x.startswith((">", " "))]
    return {"limit": LIMIT, "requests": seen}, "\n".join(said) + "\n" + "\n".join(f"{sum(n for _, n in s):6} {len(s)}" for s in seen)


def wire(tmp, api):
    """Not a recording: what the service streams, and what the package makes of it."""
    home = home_in(tmp)
    turn = {"say": "Let me look.", "tools": [["read", {"path": "cart.py"}]]}
    stub = Stub([turn])
    events = [e.decode().strip() for e in {"openai": stub_model.responses, "claude": stub_model.claude, "gemini": stub_model.gemini}[api](turn, 0)]
    tools = [{"name": "read", "description": "Read a file.", "parameters": '{"type":"object","properties":{"path":{"type":"string"}}}'}]
    a = {"api": api, "url": stub.url + ("/v1beta" if api == "gemini" else "/v1"), "ask": "What is in cart.py?", "tools": tools}
    p = subprocess.run(["ailang", "run", "--package-dir", str(ROOT), "--caps", "IO,Stream", "--stream-allow-http", "--stream-allow-localhost", "--no-print", "--entry", "main", "--args-json", json.dumps(a), str(pathlib.Path(__file__).parent / "wire.ail")],
                       cwd=ROOT, env={"PATH": os.environ["PATH"], "HOME": str(home)}, capture_output=True, text=True, timeout=100)
    lines = p.stdout.splitlines()
    assert p.returncode == 0 and len(lines) > 2, p.stdout + p.stderr
    return {"events": [json.loads(re.search(r"^data: (\{.*)$", e, re.M)[1]) for e in events if "data: {" in e], "pieces": lines[:-1], "reply": json.loads(lines[-1])}, p.stdout


def openai_responses(tmp):
    return wire(tmp, "openai")


def anthropic_messages(tmp):
    return wire(tmp, "claude")


def gemini_messages(tmp):
    return wire(tmp, "gemini")


PARTS = [new_harness, background_jobs, subagents, sessions, coding_tools, extensions, undo, web_pages, mcp_servers, mcp_login, skills, todo, questions,
         model_choice, terminal_ui, compaction, openai_responses, anthropic_messages, gemini_messages]


def shorter(clip, longest=1.6, between=0.08):
    """Cuts long waits, so that nobody watches a program think, and leaves out what is on the screen too briefly to see."""
    at = before = 0
    out = []
    for t, rows in clip["frames"]:
        at, before = at + min(t - before, longest), t
        if out and at - out[-1][0] < between:
            out[-1][1].update(zip(rows[::2], rows[1::2]))
        else:
            out.append([round(at, 2), dict(zip(rows[::2], rows[1::2]))])
    clip["frames"] = [[t, [n for pair in rows.items() for n in pair]] for t, rows in out]
    used = sorted({n for _, rows in clip["frames"] for n in rows[1::2]})
    new = {n: i for i, n in enumerate(used)}
    clip["text"] = [clip["text"][n] for n in used]
    for f in clip["frames"]:
        f[1] = [new[n] if i % 2 else n for i, n in enumerate(f[1])]
    return clip


def make(name):
    began = time.time()
    try:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="oma-", ignore_cleanup_errors=True) as tmp:
            clip, last = globals()[name](tmp)
        assert "/tmp/" not in json.dumps(clip) and "oma-" not in json.dumps(clip.get("text", "")), "a temporary folder can be seen"
        return name, shorter(clip) if "frames" in clip else clip, f"{last}\n{time.time() - began:.0f} s"
    except Exception as e:  # noqa: BLE001  (one that fails should not lose the others)
        return name, None, f"FAILED {type(e).__name__}: {e}"


if __name__ == "__main__":
    names = [p.__name__ for p in PARTS if not sys.argv[1:] or p.__name__ in sys.argv[1:]]
    clips = json.loads(OUT.read_text()[len("window.PARTS = "):-2]) if OUT.exists() else {}
    with concurrent.futures.ProcessPoolExecutor(6) as pool:
        for name, clip, last in pool.map(make, names):
            print(f"===== {name}\n{last}")
            if clip:
                clips[name] = clip
    OUT.write_text(f"window.PARTS = {json.dumps(clips, ensure_ascii=False, separators=(',', ':'))};\n")
    print({n: f"{len(json.dumps(c)) // 1000} kB, {c['frames'][-1][0] if 'frames' in c else '-'} s" for n, c in clips.items()})

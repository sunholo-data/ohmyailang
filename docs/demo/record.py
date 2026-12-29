"""Records the demos on the website: the real `oma` in a real terminal, answered by a scripted model, so it costs nothing.

    uvx --with pyte python docs/demo/record.py        writes docs/demo/demos.js
"""
import fcntl
import json
import os
import pathlib
import pty
import re
import select
import struct
import sys
import tempfile
import termios
import time

import pyte

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from stub_model import Stub  # noqa: E402

COLUMNS, ROWS = 88, 30
CART = '''def total(items):
    t = 0
    for i in items:
        t += i["price"]
    return t


assert total([{"price": 2, "count": 3}]) == 6, "three at 2.00 should cost 6.00"
print("ok")
'''
TOOL = '''module todos

import std/fs (readFile)
import std/list (filter, length)
import std/string (contains, split)

-- Count the lines with a TODO in a file.
export func count_todos(a: { path: string }) -> string! {EFFECT} =
  show(length(filter(\\l. contains(l, "TODO"), split(readFile(a.path), "\\n"))))
'''


def fix(home, work):
    (work / "cart.py").write_text(CART)
    return "cart.py fails its own check. Fix it.", [
        {"tools": [["read", {"path": "cart.py"}]]},
        {"tools": [["edit", {"path": "cart.py", "old": 't += i["price"]', "new": 't += i["price"] * i["count"]'}]]},
        {"tools": [["bash", {"command": "python3 cart.py"}]]},
        {"say": "## Fixed\n\n`total` ignored **count**, so three of an item cost the same as one. It now multiplies them.\n\n| case | before | after |\n|---|--:|--:|\n| 3 × 2.00 | 2 | 6 |\n| empty cart | 0 | 0 |\n\nThe check in `cart.py` passes.\n"},
    ]


def tool(home, work):
    (work / "api.py").write_text("# TODO: retry\n# TODO: log\nx = 1\n")
    (work / "cart.py").write_text("# TODO: discounts\n" + CART)
    path = str(home / ".oma/extensions/todos.ail")
    return "Write yourself a tool that counts TODOs, and use it on both files.", [
        {"tools": [["write", {"path": path, "content": TOOL.replace("string! {EFFECT}", "string")}]]},
        {"tools": [["write", {"path": path, "content": TOOL.replace("string! {EFFECT}", "string ! {FS}")}]]},
        {"tools": [["count_todos", {"path": "api.py"}], ["count_todos", {"path": "cart.py"}]]},
        {"say": "I have a new tool, `count_todos`. The compiler refused my first version, because its type didn't say that it reads files.\n\n| file | TODOs |\n|---|--:|\n| api.py | 2 |\n| cart.py | 1 |\n"},
    ]


def web(home, work):
    return "What size is the base model in arxiv.org/pdf/1706.03762 ?", [
        {"tools": [["web_fetch", {"url": "https://arxiv.org/pdf/1706.03762"}]]},
        {"say": "From *Attention Is All You Need*, read as a PDF:\n\n| base model | |\n|---|--:|\n| layers, each side | 6 |\n| width | 512 |\n| attention heads | 8 |\n| parameters | 65 million |\n\nIt trained in 12 hours on eight P100 GPUs.\n"},
    ]


def helpers(home, work):
    for name in ("api", "cart", "mail"):
        (work / f"{name}.py").write_text(f"def {name}():\n    pass\n")

    def model(request):
        said = json.dumps(request["input"])
        if "todo" not in [t["name"] for t in request["tools"]]:  # a helper has no list of its own
            name = re.search(r"Read (\w+)\.py", said)[1]
            if "function_call_output" not in said:
                return {"delay": 0.8, "tools": [["read", {"path": f"{name}.py"}]]}
            return {"delay": {"api": 1.2, "cart": 2.4, "mail": 1.8}[name], "say": f"{name}.py has one empty function and no test."}
        n = said.count('"function_call_output"')
        steps = [
            {"tools": [["todo", {"items": [{"text": "Look at every module", "state": "doing"}, {"text": "Say what is missing", "state": "open"}]}]]},
            {"tools": [["task", {"tasks": [{"name": m, "task": f"Read {m}.py and say what is missing."} for m in ("api", "cart", "mail")]}]]},
            {"tools": [["todo", {"items": [{"text": "Look at every module", "state": "done"}, {"text": "Say what is missing", "state": "done"}]}]]},
            {"say": "All three modules are still empty, and none has a test. **I would start with `cart`**: that is where the money is.\n"},
        ]
        return steps[min(n, 3)]
    return "Use helpers to look at all three modules at once.", model


DEMOS = [(fix, "Fix a bug"), (tool, "Write its own tool"), (web, "Read a PDF from the web"), (helpers, "Share out the work")]


class Look:
    """The colours of a terminal, as numbers into one table of styles."""
    names = {"default": "", "black": "#0f1420", "red": "#e5484d", "green": "#30a46c", "brown": "#c08015", "blue": "#3b82f6", "magenta": "#a855f7", "cyan": "#00afaf", "white": "#f2f2f2"}

    def __init__(self):
        self.styles, self.rows, self.at = [], [], {}

    def of(self, c):
        colour = lambda n: self.names.get(n, f"#{n}" if re.fullmatch("[0-9a-f]{6}", n) else "")
        s = [colour(c.fg), colour(c.bg), int(c.bold) + 2 * int(c.italics) + 4 * int(c.underscore)]
        if s not in self.styles:
            self.styles.append(s)
        return self.styles.index(s)

    def row(self, line, columns):
        runs = []
        for x in range(columns):
            c = line[x]
            n = self.of(c)
            if runs and runs[-1][1] == n:
                runs[-1][0] += c.data
            else:
                runs.append([c.data, n])
        while runs and not runs[-1][0].strip() and not self.styles[runs[-1][1]][1]:
            runs.pop()
        key = json.dumps(runs)
        if key not in self.at:
            self.at[key] = len(self.rows)
            self.rows.append(runs)
        return self.at[key]


def paced(turn):
    return {"delay": 0.9, "pace": 0.05, **turn}


def home_in(tmp):
    """An empty home folder that shares only AILANG's caches with the real one."""
    home = pathlib.Path(tmp).resolve() / "home"
    for shared in (".ailang/cache/registry", ".cache/ailang/compile"):
        (home / shared).parent.mkdir(parents=True)
        (home / shared).symlink_to(pathlib.Path.home() / shared)
    return home


class Take:
    """A program in a terminal of its own, and what its screen showed when. `env` is all it gets: none of your keys."""

    def __init__(self, look, home, work, command, columns=COLUMNS, rows=ROWS, **env):
        self.look, self.home, self.rows = look, str(home).encode(), rows
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "TERM": "xterm-256color", "COLORTERM": "truecolor", "AILANG_MCP_URL": "http://127.0.0.1:9/", **env}
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
            os.chdir(work)
            os.execve(command[0], command, env)
        self.screen = pyte.Screen(columns, rows)
        self.stream = pyte.ByteStream(self.screen)
        self.raw = b""
        self.cut()

    def cut(self):
        """Forgets what was recorded so far. The recording begins with the screen as it is now."""
        self.frames, self.last, self.began = [], [None] * self.rows, None

    def now(self):
        return "\n".join(self.screen.display)

    def run(self, seconds, until=None):
        """Goes on for so long, or until the screen is as wanted."""
        end = time.time() + seconds
        while time.time() < end:
            if select.select([self.fd], [], [], 0.04)[0]:
                try:
                    data = os.read(self.fd, 1 << 16)
                except OSError:
                    data = b""
                if not data:
                    assert not until or until(self.now()), self.now()
                    return
                self.raw += data
                # pyte has no dim text, so it becomes grey here. The temporary home folder is shown as ~.
                self.stream.feed(data.replace(b"\x1b[2m", b"\x1b[38;2;139;144;152m").replace(self.home, b"~").replace(self.home[1:], b"~"))
            now = [self.look.row(self.screen.buffer[y], self.screen.columns) for y in range(self.rows)]
            changed = [n for y, r in enumerate(now) if r != self.last[y] for n in (y, r)]
            if changed:
                self.began = self.began or time.time()
                self.frames.append([round(time.time() - self.began, 2), changed])
                self.last[:] = now
            if until and until(self.now()):
                return
        assert not until, self.now()

    def type(self, text, pace=0.045):
        for ch in text:
            os.write(self.fd, ch.encode())
            self.run(pace)
        self.run(0.4)

    def end(self, key=b"\x04"):
        """Leaves the program, and gives the recording."""
        try:
            os.write(self.fd, key)
        except OSError:
            pass
        os.close(self.fd)
        os.waitpid(self.pid, 0)
        return self.frames


def record(make, title, look):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="oma-") as tmp:
        home = home_in(tmp)
        work = home / "cart"
        work.mkdir()
        ask, script = make(home, work)
        stub = Stub((lambda r: paced(script(r))) if callable(script) else [paced(t) for t in script])
        take = Take(look, home, work, [str(ROOT / "bin/oma")], OMA_MODEL="gpt-demo", OPENAI_API_KEY="fake", OMA_OPENAI_URL=stub.url + "/v1")
        take.run(30, lambda s: "Tab changes" in s)
        take.run(0.8)
        take.type(ask)
        os.write(take.fd, b"\r")
        take.run(1.5)
        take.run(90, lambda s: re.search(r"⬡ \S.* in \d+ s", s) and "Esc stops" not in s.split("─")[1])
        take.run(0.5)
        print(take.now())
        frames = take.end()
        assert "/tmp" not in json.dumps(look.rows), [r for r in look.rows if "/tmp" in json.dumps(r)][:3]
        return {"title": title, "ask": ask, "frames": frames}


if __name__ == "__main__":
    look = Look()
    only = sys.argv[1:]
    demos = [record(f, t, look) for f, t in DEMOS if not only or f.__name__ in only]
    out = json.dumps({"columns": COLUMNS, "rows": ROWS, "styles": look.styles, "text": look.rows, "demos": demos}, ensure_ascii=False, separators=(",", ":"))
    (pathlib.Path(__file__).parent / "demos.js").write_text(f"window.DEMOS = {out};\n")
    print(f"{len(out) // 1000} kB", [d["frames"][-1][0] for d in demos])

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

    def row(self, line):
        runs = []
        for x in range(COLUMNS):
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


def record(make, title, look):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="oma-") as tmp:
        home = pathlib.Path(tmp).resolve() / "home"
        work = home / "cart"
        work.mkdir(parents=True)
        for shared in (".ailang/cache/registry", ".cache/ailang/compile"):
            (home / shared).parent.mkdir(parents=True)
            (home / shared).symlink_to(pathlib.Path.home() / shared)
        ask, script = make(home, work)
        stub = Stub((lambda r: paced(script(r))) if callable(script) else [paced(t) for t in script])
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "TERM": "xterm-256color", "COLORTERM": "truecolor", "OMA_MODEL": "gpt-demo", "OPENAI_API_KEY": "fake", "OMA_OPENAI_URL": stub.url + "/v1"}
        pid, fd = pty.fork()
        if pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLUMNS, 0, 0))
            os.chdir(work)
            os.execve(str(ROOT / "bin/oma"), ["oma"], env)
        screen = pyte.Screen(COLUMNS, ROWS)
        stream = pyte.ByteStream(screen)
        frames, last, began = [], [None] * ROWS, None

        def run(seconds, until=None):
            nonlocal began
            end = time.time() + seconds
            while time.time() < end:
                if select.select([fd], [], [], 0.04)[0]:
                    try:
                        data = os.read(fd, 1 << 16)
                    except OSError:
                        return
                    # pyte has no dim text, so it becomes grey here. The temporary home folder is shown as ~.
                    stream.feed(data.replace(b"\x1b[2m", b"\x1b[38;2;139;144;152m").replace(str(home).encode(), b"~").replace(str(home)[1:].encode(), b"~"))
                now = [look.row(screen.buffer[y]) for y in range(ROWS)]
                changed = [n for y, r in enumerate(now) if r != last[y] for n in (y, r)]
                if changed:
                    began = began or time.time()
                    frames.append([round(time.time() - began, 2), changed])
                    last[:] = now
                if until and until("\n".join(screen.display)):
                    return
            assert not until, "\n".join(screen.display)

        run(30, lambda s: "Tab changes" in s)
        run(0.8)
        for ch in ask:
            os.write(fd, ch.encode())
            run(0.045)
        run(0.4)
        os.write(fd, b"\r")
        run(1.5)
        run(90, lambda s: re.search(r"⬡ \S.* in \d+ s", s) and "Esc stops" not in s.split("─")[1])
        run(0.5)
        print("\n".join(screen.display))
        os.write(fd, b"\x04")
        os.close(fd)
        os.waitpid(pid, 0)
        assert "/tmp" not in json.dumps(look.rows), [r for r in look.rows if "/tmp" in json.dumps(r)][:3]
        return {"title": title, "ask": ask, "frames": frames}


if __name__ == "__main__":
    look = Look()
    only = sys.argv[1:]
    demos = [record(f, t, look) for f, t in DEMOS if not only or f.__name__ in only]
    out = json.dumps({"columns": COLUMNS, "rows": ROWS, "styles": look.styles, "text": look.rows, "demos": demos}, ensure_ascii=False, separators=(",", ":"))
    (pathlib.Path(__file__).parent / "demos.js").write_text(f"window.DEMOS = {out};\n")
    print(f"{len(out) // 1000} kB", [d["frames"][-1][0] for d in demos])

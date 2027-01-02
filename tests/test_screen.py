"""The interactive screen, in a real pseudo-terminal, read back through a terminal emulator."""
import base64
import fcntl
import hashlib
import json
import os
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time

import pyte
import pytest

from test_extensions import COUNT, folder
from test_oma import OMA, group, oma  # noqa: F401  (the fixture)
from stub_model import limit, Stub

ESC, CTRL_C, CTRL_D, UP = "\x1b", "\x03", "\x04", "\x1b[A"


class Screen:
    def __init__(self, oma, script, *args, columns=80, rows=30, ready=" in, 0 out", **env):
        self.stub = oma.stub = Stub(script)
        self.term = pyte.HistoryScreen(columns, rows, history=5000)
        self.stream = pyte.ByteStream(self.term)
        self.raw = b""
        env = {"PATH": os.environ["PATH"], "AILANG_MCP_URL": "http://127.0.0.1:9/", "HOME": str(oma.dir.parent / "home"), "TERM": "xterm-256color", "OMA_MODEL": "ollama:stub",
               "OLLAMA_HOST": self.stub.url, "AILANG_OLLAMA_ENDPOINT": self.stub.url, "OMA_OPENAI_URL": self.stub.url + "/v1",
               "OMA_CLAUDE_URL": self.stub.url + "/v1", "OMA_GEMINI_URL": self.stub.url + "/v1beta", **env}
        # Not pty.fork: the scripted model runs in a thread, and a forked copy of a program with threads can lock up.
        self.fd, end = pty.openpty()
        fcntl.ioctl(end, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
        self.p = subprocess.Popen([sys.executable, "-c", "import os, sys; os.login_tty(0); os.execv(sys.argv[1], sys.argv[1:])", str(OMA), *args], cwd=oma.dir, env=env, stdin=end)
        os.close(end)
        self.pid = self.p.pid
        self.code = None
        self.wait(ready)

    def pump(self, seconds=0.02):
        if select.select([self.fd], [], [], seconds)[0]:
            try:
                data = os.read(self.fd, 65536)
            except OSError:
                data = b""
            if not data:
                return False
            self.raw += data
            self.stream.feed(data)
        return True

    def now(self):
        """The visible rows."""
        return "\n".join(r.rstrip() for r in self.term.display)

    def all(self):
        """The visible rows and the history above them."""
        old = ["".join(row[x].data for x in range(self.term.columns)).rstrip() for row in self.term.history.top]
        return "\n".join(old) + "\n" + self.now()

    def wait(self, what, seconds=15):
        done = what if callable(what) else lambda: what in self.now()
        end = time.time() + limit(seconds)
        while time.time() < end:
            if done():
                return self
            if not self.pump():
                break
        assert done(), f"never saw {what!r} in:\n{self.all()}"
        return self

    def rest(self, seconds=0.4):
        end = time.time() + seconds
        while time.time() < end:
            self.pump()
        return self

    def running(self):
        return " s · Esc stops" in self.now()

    def type(self, text):
        if re.match(r"/(rewind|new|undo|redo|compact)\b", text):  # refused until the run has ended, which is a moment after its last words
            self.wait(lambda: not self.running())
        for c in ([text] if text.startswith(ESC) else text):
            os.write(self.fd, c.encode())
            time.sleep(0.01)
            self.pump(0)
        return self

    def enter(self):
        self.rest(0.05)
        os.write(self.fd, b"\r")
        return self

    def close(self):
        """Wait for oma to end by itself; its exit code, or None if it had to be killed."""
        end = time.time() + limit(8)
        while time.time() < end and self.pump():
            pass
        return self.kill()

    def kill(self):
        if self.fd is None:
            return self.code
        os.close(self.fd)  # first: on macOS a process can't finish exiting with unread output
        self.fd = None
        for i in range(100):
            self.code = self.p.poll()
            if self.code is not None:
                return self.code
            if i == 20:
                os.kill(self.pid, signal.SIGKILL)
            time.sleep(0.05)


@pytest.fixture
def screen(oma):
    opened = []

    def start(script, *args, **kw):
        opened.append(Screen(oma, script, *args, **kw))
        return opened[-1]
    yield start
    for s in opened:
        s.kill()


def users(stub, request=-1):
    return [m["content"] for m in stub.seen[request]["messages"] if m["role"] == "user"]


def test_a_job_on_the_screen(oma, screen):
    (oma.dir / "a.py").write_text("x = 1\nprint(x)\n")
    s = screen([
        {"tools": [["edit", {"path": "a.py", "old": "x = 1", "new": "x = 2"}], ["bash", {"command": "seq 20"}]]},
        {"say": "# Done\n\nx is **now** `2`."},
    ])
    s.type("change x").enter().wait("x is now 2.").rest()
    seen = s.now()
    for part in ("λ change x", "⬢ edit a.py", "! {FS}", "- x = 1", "+ x = 2", "⬢ bash seq 20", "! {Process}", "... ", "more lines", "Done"):
        assert part in seen, (part, seen)
    assert "200 in, 20 out" in seen and "Esc stops" not in seen.split("Done")[1]
    assert (oma.dir / "a.py").read_text().startswith("x = 2")
    assert s.type(CTRL_D).close() == 0 and "oma --resume goes on" in s.now()


def test_typing_while_it_works_queues_the_next_message(oma, screen):
    s = screen([{"say": "first answer", "delay": 1.5}, {"say": "second answer"}])
    s.type("one").enter().wait(" s · Esc stops")
    s.type("two").enter().wait("next: two")
    s.wait("second answer").rest()
    assert users(s.stub) == ["one", "two"]
    assert s.now().index("first answer") < s.now().index("λ two") < s.now().index("second answer")
    assert "next:" not in s.now()


def test_esc_stops_the_run_and_the_model_call(oma, screen):
    s = screen([{"say": "never", "delay": 20}, {"say": "back"}])
    s.type("go").enter().wait(lambda: s.stub.seen)
    session = str(oma.sessions()[0])
    workers = lambda: subprocess.run(["pgrep", "-f", f"worker.*{session}|{session}.*worker"], capture_output=True, text=True).stdout.split()
    assert workers()
    s.type("later").enter().wait("next: later")
    begun = time.time()
    s.type(ESC).wait("Stopped.")
    assert time.time() - begun < 5
    s.rest(0.3)
    assert not workers() and "λ later" in s.now()       # the waiting message is back in the box
    s.enter().wait("back")
    assert users(s.stub) == ["go", "later"]


def test_a_key_ailang_does_not_know_is_only_itself_lost(oma, screen):
    s = screen([{"say": "ok", "delay": 1}])
    for key in ("\x01", "\x1b\r", "\x1b[1;5D", "\x1b[13;2u", "\x1b[Z"):
        s.type("a").rest(0.05)
        os.write(s.fd, key.encode())
        s.rest(0.1)
    os.write(s.fd, b"x\x01y")  # in the same instant, nothing is lost
    s.type("b").enter().wait(" s · Esc stops")
    os.write(s.fd, b"\x0f")
    s.rest(0.2)
    s.type("c").wait("ok").rest()
    assert users(s.stub) == ["aaaaaxyb"] and "λ c" in s.now()


def test_editing_keys_and_history(oma, screen):
    s = screen([{"say": "one"}, {"say": "two"}])
    s.type("helo").type("\x1b[D").type("l").type("\x1b[H").type("X").type("\x1b[3~").type("\x7f").type("\x1b[F").type("!").rest()
    assert "λ ello!" in s.now()
    s.enter().wait("one").rest()
    s.type("draft").type(UP).rest()
    assert "λ ello!" in s.now()
    s.type(CTRL_C).rest()
    s.type("next").enter().wait("two").rest()
    assert users(s.stub) == ["ello!", "next"]
    s.type(UP).type(UP).rest()
    assert s.now().count("λ ello!") == 2
    s.type("\x1b[B").rest()
    assert s.now().count("λ next") == 2
    rows = s.now().split("\n")
    assert rows[rows.index("one") + 1] == ""


def test_pasted_lines_are_one_message(oma, screen):
    s = screen([{"say": "ok"}])
    os.write(s.fd, b"def f():\r    pass\r\rf()")
    s.rest()
    s.type("\\").enter().type("end").enter().wait("ok")
    assert users(s.stub) == ["def f():\n    pass\n\nf()\nend"]


def test_long_replies_go_into_the_terminal_history(oma, screen):
    text = "\n".join(f"line {i}" for i in range(100)) + "\n```\n" + "  code " + "x" * 100 + "\n```\n" + "word " * 40
    s = screen([{"say": text}], rows=20)
    s.type("go").enter().wait("100 in").rest()
    everything = s.all()
    for i in range(100):
        assert everything.count(f"line {i}\n") == 1, (i, everything)
    assert "  code xxx" in everything and everything.count("word") == 40


def test_a_narrow_window_and_a_resize(oma, screen):
    s = screen([{"say": "word " * 30}, {"say": "after"}], columns=60)
    fcntl.ioctl(s.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 40, 0, 0))
    os.kill(s.pid, signal.SIGWINCH)
    s.term.resize(24, 40)
    s.wait(lambda: "─" * 39 in [r.rstrip() for r in s.now().split("\n")]).rest()  # drawn again
    s.type("go").enter().wait("100 in").rest()
    assert s.now().count("word") == 30
    after = s.now().split("\nλ go\n")[1]  # above it, the terminal may leave a piece of the old box
    assert after.split("\n").count("─" * 39) == 2 and "─" * 40 not in after  # drawn for the new width


def test_a_resize_just_after_enter_is_not_lost(oma, screen):
    s = screen([{"say": "hello"}], columns=60)
    os.kill(s.pid, signal.SIGSTOP)  # so that both are waiting when it reads on
    try:
        s.type("go").enter()
        fcntl.ioctl(s.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 40, 0, 0))
        os.kill(s.pid, signal.SIGWINCH)
        s.term.resize(24, 40)
    finally:
        os.kill(s.pid, signal.SIGCONT)
    s.wait("100 in").wait(lambda: "─" * 39 in s.now().split("\n"), 5)


def test_commands_on_the_screen(oma, screen):
    (folder(oma) / "c.ail").write_text('module c\n-- Review some code.\nexport pure func cmd_review(a: { text: string }) -> string = "Review ${a.text} closely"\n')
    s = screen([{"say": "reviewed"}, {"say": "fresh"}])
    assert "extension c loaded" in s.now()
    s.type("/help").enter().wait("/review  Review some code.")
    other = oma.sessions()[0].parent / "9999999999999.jsonl"  # a newer session in the same folder
    other.write_text(oma.sessions()[0].read_text())
    s.type("/review it").enter().wait("reviewed").wait(lambda: " s · Esc stops" not in s.now()).rest()
    assert users(s.stub) == ["Review it closely"] and "Review it" not in other.read_text()
    assert s.all().count("extension c loaded") == 1
    other.unlink()
    s.type("/new").enter().wait("A new session.")
    s.type("/model ollama:other").enter().wait("next message goes to ollama:other")
    s.type("/model ollama:stub").enter().rest()
    s.type("hi").enter().wait("fresh")
    assert users(s.stub) == ["hi"] and s.stub.seen[-1]["messages"][0]["role"] == "system" and len(oma.sessions()) == 2
    assert s.type("/quit").enter().close() == 0


def test_tab_goes_to_the_next_model(oma, screen):
    (oma.home / ".oma").mkdir(exist_ok=True)
    (oma.home / ".oma/models").write_text("model one ollama:stub\nmodel two ollama:other\nmodel closed gpt-6-luna\n")
    s = screen([{"say": "from the other"}])
    s.wait("Tab changes the model").type("\t").wait("ollama:other").type("\t").rest().type("x\t").wait("λ x").rest()
    assert "ollama:other" not in s.now()  # round the list, past those without a key, and not while there is text
    s.type("\x7f\t").wait("ollama:other").type("hi").enter().wait("from the other")
    assert s.stub.seen[-1]["model"] == "other" and "next message goes" not in s.all()


def test_resume_shows_the_conversation(oma, screen):
    assert oma([{"say": "old answer"}], "old question") == 0
    s = screen([{"say": "fresh reply"}], "--resume").wait("old answer")
    assert "λ old question" in s.now()
    s.type("more").enter().wait("fresh reply")
    assert users(s.stub) == ["old question", "more"]


def test_resume_skips_an_empty_screen_session(oma, screen):
    s = screen([])
    assert s.type(CTRL_D).close() == 0 and len(oma.sessions()) == 1
    assert oma([], "--resume", "again") == 1 and "no session to resume" in oma.err
    assert oma([{"say": "old answer"}], "old question") == 0
    s = screen([])
    assert s.type(CTRL_D).close() == 0 and len(oma.sessions()) == 3
    s = screen([{"say": "fresh reply"}], "--resume").wait("old answer")
    assert "λ old question" in s.now()
    s.type("more").enter().wait("fresh reply")
    assert users(s.stub) == ["old question", "more"]


def test_failures_are_shown(oma, screen):
    s = screen([{"status": 401}, {"say": "good"}])
    s.type("go").enter().wait("This run failed.")
    s.type("again").enter().wait("good")


def test_model_text_cannot_draw(oma, screen):
    s = screen([{"tools": [["bash", {"command": "printf '\\033[2J\\033]0;title\\007x'"}]]}, {"say": "a\x1b[2Jb\x1b]0;t\x07"}])
    s.type("go").enter().wait("a[2Jb").rest()
    assert "λ go" in s.now() and s.term.title == ""


def test_direction_marks_are_visible_for_approval_and_filtered_from_output(oma, screen):
    output = "left\x0e\x85\u2066right"
    (oma.dir / "bad.txt").write_text(output + "\n")
    command = "cat bad.txt # x\u202ey\u2069"
    s = screen([{"tools": [["bash", {"command": command}]]}, {"say": "all done"}], "--ask")
    s.type("go").enter().wait("Allow?")
    assert "x[U+202E]y[U+2069]" in s.now()
    s.type("y").enter().wait("all done")
    assert "leftright" in s.all()
    assert all(c.encode() not in s.raw for c in "\x0e\x85\u2066\u202e\u2069")
    assert output in oma.results()[0]  # Only the display changes.


def test_the_context_limit_reaches_each_run(oma, screen):
    (oma.dir / "a").write_text("line\n" * 2000)
    s = screen([{"tools": [["read", {"path": "a"}]]}, {"tools": [["bash", {"command": "true"}]], "in": 500}, {"tools": [["bash", {"command": "true"}]], "in": 7000}, {"say": "noted", "in": 7000}, {"say": "fine now"}], "--context", "6000")
    s.type("go").enter().wait("fine now").rest()
    assert "made room" in s.all()
    assert ["write down every fact" in str(r) for r in s.stub.seen] == [False] * 3 + [True] * 2
    s.type("/compact").enter().wait("nothing to leave out")
    s.type(CTRL_D).close()
    s = screen([], "--resume").wait("fine now")
    assert "noted" in s.now() and "harness>" not in s.all()


def test_flags_reach_each_run(oma, screen):
    (folder(oma) / "count.ail").write_text(COUNT)
    s = screen([{"tools": [["bash", {"command": "true"}]]}] * 3, "--no-extensions", "--max-steps", "1")
    s.type("go").enter().wait("stopped after 1 steps")
    assert "count_lines" not in str(s.stub.seen[0]["tools"])


def test_no_terminal_or_plain_stays_line_by_line(oma):
    p = oma.start([{"say": "hi"}], TERM="xterm")
    out, err = p.communicate("one\n", timeout=limit(60))
    assert out == "hi\n" and "\x1b" not in out + err


class Tern(Screen):
    """A stand-in for Tern: it answers the first question, says what it has drawn, and collects what it is sent."""
    drawn, slow = 0, False

    def pump(self, seconds=0.02):
        going = super().pump(seconds)
        if not getattr(self, "answered", False) and b"\x1b[c" in self.raw:
            self.answered = True
            os.write(self.fd, b"\x1b_ts")
            time.sleep(0.05)  # an answer may come in parts
            os.write(self.fd, b'p;r;{"r":"hello","v":1,"term":"tern","kinds":["md","web"]}\x1b\\\x1b[?62;52;c')
        frames = [json.loads(b)["s"] for v, b in self.messages() if v == "f"] if b"_tsp;f;" in self.raw[self.seen:] else []
        if frames and frames[-1] > self.drawn and not self.slow:
            assert frames[-1] - self.drawn <= 2, "more frames than Tern takes at once"
            self.seen, self.drawn = len(self.raw), frames[-1]
            self.say(ev="ack", s=self.drawn)
        return going

    seen = 0

    def say(self, **event):
        os.write(self.fd, b"\x1b_tsp;e;" + json.dumps({"sf": "oma", **event}).encode() + b"\x1b\\")
        return self

    def messages(self):
        """(verb, body) of each whole message, with its parts joined."""
        out, parts = [], {}
        for m in re.finditer(rb"\x1b_tsp;(\w);((?:[\w-]+=[^;]*;)*)(.*?)\x1b\\", self.raw, re.S):
            assert len(m[0]) < 65536 + 100
            keys = dict(p.split(b"=", 1) for p in m[2].split(b";") if p)
            parts.setdefault(keys.get(b"c"), []).append(m[3])
            if b"m" not in keys:
                out.append((m[1].decode(), b"".join(parts.pop(keys.get(b"c"))).decode()))
        return out

    def running(self):
        return not self.tree()["run"][1]["hidden"]

    def tree(self):
        """The document after every frame, as Tern would hold it: id -> [kind, props, parent]."""
        nodes, order = {"oma": ["col", {}, None]}, 0

        def add(n, parent):
            assert n["id"] not in nodes and parent in nodes, n["id"]
            nodes[n["id"]] = [n["k"], dict(n["p"]), parent]
            for c in n["c"]:
                add(c, n["id"])
        for verb, body in self.messages():
            if verb != "f":
                continue
            frame = json.loads(body)
            assert frame["s"] > order
            order = frame["s"]
            for op in frame["ops"]:
                if op[0] == "add":
                    add(op[4], op[2])
                elif op[0] == "set":
                    nodes[op[1]][1].update(op[2])
                elif op[0] == "del":
                    gone = {op[1]}
                    while more := {i for i, (_, _, up) in nodes.items() if up in gone} - gone:
                        gone |= more
                    nodes = {i: n for i, n in nodes.items() if i not in gone}
                elif op[0] == "text":
                    nodes[op[1]][1]["text"] += op[3]
        return nodes

    def now(self):
        return "\n".join(str(p) for _, p, _ in self.tree().values()) + (self.raw[-200:].decode(errors="ignore") if self.raw else "")


@pytest.fixture
def tern(oma):
    opened = []

    def start(script, *args, **kw):
        opened.append(Tern(oma, script, *args, TERM_PROGRAM="tern", **kw))
        return opened[-1]
    yield start
    for s in opened:
        s.kill()


def test_tern_is_found_over_ssh(oma):
    s = Tern(oma, [{"say": "hi"}], SSH_CONNECTION="10.0.0.1 1 10.0.0.2 22")  # ssh passes no TERM_PROGRAM on
    try:
        s.wait(lambda: kinds(s, "image"))
    finally:
        s.kill()


def kinds(s, kind):
    return [p for k, p, _ in s.tree().values() if k == kind]


def test_tern_draws_the_screen_itself(oma, tern):
    (oma.dir / "a.py").write_text("x = 1\n")
    s = tern([{"tools": [["edit", {"path": "a.py", "old": "x = 1", "new": "x = 2"}], ["bash", {"command": "seq 20; exit 3"}]], "in": 50000}, {"say": "# Done\n\n| a | b |\n|---|---|\n| 1 | \U0001f600 |"}])
    s.type("change \U0001f600x").rest()
    assert s.tree()["ed"][1]["text"] == "change \U0001f600x" and s.tree()["ed"][1]["cursor"] == 10
    s.enter().wait("| a | b |").rest()
    edit, bash = kinds(s, "tool")
    assert (edit["status"], edit["target"], edit["targetKind"], edit["badges"][0]["text"]) == ("done", "a.py", "path", "! {FS}")
    assert (bash["status"], bash["exit"], bash["targetKind"], bash["badges"][0]["text"]) == ("error", 3, "command", "! {Process}")
    assert kinds(s, "diff")[0]["text"] == "- x = 1\n+ x = 2" and [a["text"][:4] for a in kinds(s, "ansi") if "role" not in a] == ["1\n2\n"]
    reply = [p for p in kinds(s, "md") if p.get("chatPart") != "prompt"]
    assert reply == [{"text": "# Done\n\n| a | b |\n|---|---|\n| 1 | \U0001f600 |\n", "stream": False}]
    t = s.tree()
    assert t["ed"][1]["text"] == "" and t["run"][1]["hidden"] and t["bar.c"][1]["label"] == "0% full"
    # the picture is the one named, and nothing but messages to Tern was drawn
    blob = next(b for v, b in s.messages() if v == "b")
    assert hashlib.sha256(base64.b64decode(blob)).hexdigest() == kinds(s, "image")[0]["blob"]
    drawn = re.sub(rb"\x1b_.*?\x1b\\|\x1b\[c", b"", s.raw, flags=re.S)
    assert b"Oh My" not in drawn and b"Done" not in drawn
    assert s.type(CTRL_D).close() == 0 and [v for v, _ in s.messages()][-1] == "x"


def test_esc_stops_the_command_too(oma, screen):
    s = screen([{"tools": [["bash", {"command": "echo $$ > pid; sleep 41; true"}]]}, {"say": "x"}])
    s.type("go").enter().wait(lambda: (oma.dir / "pid").exists()).rest()
    assert group(oma)
    s.type(ESC).wait("Stopped.").wait(lambda: not group(oma), 5)


def test_tern_shows_waiting_messages_and_a_stop(oma, tern):
    s = tern([{"tools": [["bash", {"command": "sleep 20"}]]}, {"say": "x"}])
    s.type("go").enter().wait(lambda: kinds(s, "tool"))
    assert not s.tree()["run"][1]["hidden"] and s.tree()["run.w"][1]["text"]
    s.type("later").enter().wait("Next: later")
    s.type(ESC).wait("Stopped.").rest()
    assert "This run failed." not in str(s.tree())
    assert kinds(s, "tool")[0]["status"] == "cancelled" and s.tree()["run"][1]["hidden"] and s.tree()["ed"][1]["text"] == "later"


def box(s):
    p = s.tree()["ed"][1]
    return p["text"], p["cursor"]


def test_tern_edits_the_message_box(oma, tern):
    s = tern([{"say": "hi"}]).type("a \U0001f600 cat").rest()
    s.say(ev="edit", id="ed", **{"from": 5, "to": 8}, text="dog", cursor=8, len=8).rest()  # a selection typed over; the emoji counts twice
    assert box(s) == ("a \U0001f600 dog", 8)
    s.say(ev="edit", id="ed", **{"from": 2, "to": 2}, text="", cursor=2, len=8).rest()  # a click
    s.type("big ").rest()
    assert box(s) == ("a big \U0001f600 dog", 6)
    s.say(ev="edit", id="ed", **{"from": 0, "to": 9}, text="late", cursor=4, len=9).rest()  # made for a text that has changed since
    s.say(ev="nothing we know").say(ev="action", id="gone", act="click").rest()
    assert box(s) == ("a big \U0001f600 dog", 6)
    s.enter().wait(lambda: any(p["text"].strip() == "hi" for p in kinds(s, "md")))
    assert users(s.stub) == ["a big \U0001f600 dog"]


def test_a_slow_tern_gets_fewer_and_larger_frames(oma, tern):
    s = tern([{"say": "hi"}]).rest()
    s.slow = True
    s.type("slowly").rest()
    before = [v for v, _ in s.messages()].count("f")
    assert before - s.drawn == 2 and box(s)[0] != "slowly"
    s.slow = False
    s.wait(lambda: box(s)[0] == "slowly")


def test_what_tern_says_right_after_enter_is_heard(oma, tern):
    s = tern([{"say": "hello there"}]).rest()
    s.slow = True
    s.type("go").rest()
    last = max(json.loads(b)["s"] for v, b in s.messages() if v == "f")
    os.write(s.fd, b"\r\x1b_tsp;e;" + json.dumps({"ev": "ack", "sf": "oma", "s": last}).encode() + b"\x1b\\")
    s.wait(lambda: any(p["text"] == "go" for p in kinds(s, "md")))


def test_nothing_from_tern_is_left_for_the_shell(oma, tern):
    s = tern([]).rest()
    s.type(CTRL_D).wait(lambda: s.messages()[-1][0] == "x").say(ev="ack", s=99)
    left = []
    while s.pump():
        left = select.select([s.fd], [], [], 0)[0]
    assert s.kill() == 0 and b"tsp;e" not in s.raw


def test_a_long_conversation_reaches_tern_in_parts(oma, tern):
    assert oma([{"say": "word = 1; " * 9000}], "old question") == 0
    s = tern([], "--resume").wait("old question")
    assert "word = 1; " * 9000 in [p["text"] for p in kinds(s, "md")][1]


@pytest.mark.parametrize("env", [{"TERN_TSP": "0"}, {"TMUX": "x"}, {"TERM_PROGRAM": "iTerm.app", "SSH_CONNECTION": "x"}])
def test_tern_is_not_asked_when_turned_off_or_in_tmux(oma, screen, env):
    s = screen([], **{"TERM_PROGRAM": "tern", **env})
    assert b"tsp" not in s.raw and "Oh My AILANG" in s.now()


def test_a_terminal_that_only_says_it_is_tern_gets_the_usual_screen(oma, screen):
    s = screen([{"say": "hi"}], TERM_PROGRAM="tern")  # nothing answers, so the wait runs out
    assert "Oh My AILANG" in s.now() and b"_tsp;q;" in s.raw and b"_tsp;o;" not in s.raw
    s.type("go").enter().wait("hi")


@pytest.mark.parametrize("env,has,lacks", [({}, "38;5;", "38;2;"), ({"COLORTERM": "truecolor"}, "38;2;231;60;23", "zz"), ({"NO_COLOR": "1"}, "Oh My AILANG", "38;")])
def test_colours_follow_the_terminal(oma, screen, env, has, lacks):
    s = screen([{"say": "**hi**"}], **env)
    s.type("go").enter().wait("hi")
    raw = s.raw.decode(errors="ignore")  # the last character may be only half here
    assert has in raw and lacks not in raw


def test_a_table_is_drawn_while_it_is_written_and_once_when_done(oma, screen):
    s = screen([{"say": "| a | b |\n|---|---|\n| one | 2 |\n\nafter **it**"}])
    s.type("go").enter().wait("after it").rest()
    assert s.all().count("one │ 2") == 1 and "|---|" not in s.all()


def test_output_cannot_talk_to_tern(oma, tern):
    (oma.dir / "evil.txt").write_bytes(b'x\x1b\\\x1b_tsp;x;{"id":"oma"}\x1b\\ y\x07\x9c z\n')
    s = tern([{"tools": [["bash", {"command": "cat evil.txt"}]]}, {"say": "a \x1b\\\x1b_tsp;x;{}\x1b\\ b"}])
    s.type("go").enter().wait(lambda: any(" b" in p["text"] for p in kinds(s, "md"))).rest()
    assert [v for v, _ in s.messages() if v == "x"] == []
    assert s.type(CTRL_D).close() == 0 and [v for v, _ in s.messages()].count("x") == 1


@pytest.mark.parametrize("columns,rows", [(40, 30), (80, 12)])
def test_a_small_terminal_gets_a_small_welcome(oma, screen, columns, rows):
    s = screen([], columns=columns, rows=rows)
    assert "⬢ Oh My AILANG" in s.all() and "▀▀▀" not in s.all()
    assert all(len(r) < columns for r in s.now().split("\n"))


def test_an_edit_is_not_repeated_but_its_error_is_shown(oma, screen):
    (oma.dir / "a.txt").write_text("one\n")
    s = screen([{"tools": [["edit", {"path": "a.txt", "old": "one", "new": "two"}]]}, {"tools": [["edit", {"path": "a.txt", "old": "zzz", "new": "y"}]]}, {"say": "Done"}])
    s.type("go").enter().wait("Done").rest()
    assert "edited a.txt" not in s.all() and "error:" in s.all()


def test_a_reply_stands_apart_and_a_last_table_is_kept(oma, screen):
    s = screen([{"say": "Looking", "tools": [["bash", {"command": "echo out"}]], "in": 1000}, {"say": "Found:\n\n| a | b |\n|---|---|\n| one | 2 |", "in": 50000}])
    s.type("go").enter().wait("50% full").rest()
    rows = [r.strip() for r in s.all().split("\n")]
    assert rows[rows.index("Found:") - 1] == "" and rows[rows.index("Looking") + 1] == ""
    assert s.all().count("one │ 2") == 1
    s.type("/help").enter().wait("/quit").rest()
    assert s.all().count("one │ 2") == 1


def test_long_results_and_replies_do_not_break_the_screen(oma, screen):
    (oma.dir / "big").write_text("a fact\n" * 20000)
    (oma.dir / "wide").write_text("x" * 150000)
    s = screen([{"tools": [["bash", {"command": "cat big"}], ["bash", {"command": "cat wide"}], ["write", {"path": "w", "content": "line\n" * 20000}]]},
                {"say": "Finished " + "y" * 60000 + "\n\nend"}, {"say": "after"}])
    s.type("go").enter().wait("end").rest()
    s.type("more").enter().wait("after")

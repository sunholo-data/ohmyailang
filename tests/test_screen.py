"""The interactive screen, in a real pseudo-terminal, read back through a terminal emulator."""
import fcntl
import os
import pty
import select
import signal
import struct
import subprocess
import termios
import time

import pyte
import pytest

from test_extensions import COUNT, folder
from test_oma import OMA, oma  # noqa: F401  (the fixture)
from stub_model import Stub

ESC, CTRL_C, CTRL_D, UP = "\x1b", "\x03", "\x04", "\x1b[A"


class Screen:
    def __init__(self, oma, script, *args, columns=80, rows=30, **env):
        self.stub = oma.stub = Stub(script)
        self.term = pyte.HistoryScreen(columns, rows, history=5000)
        self.stream = pyte.ByteStream(self.term)
        self.raw = b""
        env = {"PATH": os.environ["PATH"], "HOME": str(oma.dir.parent / "home"), "TERM": "xterm-256color", "OMA_MODEL": "ollama:stub",
               "OLLAMA_HOST": self.stub.url, "AILANG_OLLAMA_ENDPOINT": self.stub.url, "OMA_OPENAI_URL": self.stub.url + "/v1", **env}
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
            os.chdir(oma.dir)
            os.execve(OMA, [str(OMA), *args], env)
        self.code = None
        self.wait(" in, 0 out")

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
        end = time.time() + seconds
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

    def type(self, text):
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
        end = time.time() + 8
        while time.time() < end and self.pump():
            pass
        return self.kill()

    def kill(self):
        if self.fd is None:
            return self.code
        os.close(self.fd)  # first: on macOS a process can't finish exiting with unread output
        self.fd = None
        for i in range(100):
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.code = os.waitstatus_to_exitcode(status)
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
    for part in ("> change x", "- edit a.py", "- x = 1", "+ x = 2", "- bash seq 20", "... ", "more lines", "# Done"):
        assert part in seen, (part, seen)
    assert "200 in, 20 out" in seen and "working" not in seen
    assert (oma.dir / "a.py").read_text().startswith("x = 2")
    assert s.type(CTRL_D).close() == 0 and "oma --resume goes on" in s.now()


def test_typing_while_it_works_queues_the_next_message(oma, screen):
    s = screen([{"say": "first answer", "delay": 1.5}, {"say": "second answer"}])
    s.type("one").enter().wait("working")
    s.type("two").enter().wait("next: two")
    s.wait("second answer").rest()
    assert users(s.stub) == ["one", "two"]
    assert s.now().index("first answer") < s.now().index("> two") < s.now().index("second answer")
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
    assert not workers() and "> later" in s.now()       # the waiting message is back in the box
    s.enter().wait("back")
    assert users(s.stub) == ["go", "later"]


def test_a_key_ailang_does_not_know_is_only_itself_lost(oma, screen):
    s = screen([{"say": "ok", "delay": 1}])
    for key in ("\x01", "\x1b\r", "\x1b[1;5D", "\x1b[13;2u", "\x1b[Z"):
        s.type("a").rest(0.05)
        os.write(s.fd, key.encode())
        s.rest(0.1)
    s.type("b").enter().wait("working")
    os.write(s.fd, b"\x0f")
    s.rest(0.2)
    s.type("c").wait("ok").rest()
    assert users(s.stub) == ["aaaaab"] and "> c" in s.now()


def test_editing_keys_and_history(oma, screen):
    s = screen([{"say": "one"}, {"say": "two"}])
    s.type("helo").type("\x1b[D").type("l").type("\x1b[H").type("X").type("\x1b[3~").type("\x7f").type("\x1b[F").type("!").rest()
    assert "> ello!" in s.now()
    s.enter().wait("one").rest()
    s.type("draft").type(UP).rest()
    assert "> ello!" in s.now()
    s.type(CTRL_C).rest()
    s.type("next").enter().wait("two").rest()
    assert users(s.stub) == ["ello!", "next"]
    s.type(UP).type(UP).rest()
    assert s.now().count("> ello!") == 2
    s.type("\x1b[B").rest()
    assert s.now().count("> next") == 2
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
    s.rest()
    s.type("go").enter().wait("100 in").rest()
    assert s.now().count("word") == 30
    after = s.now().split("\n> go\n")[1]  # above it, the terminal may leave a piece of the old box
    assert after.split("\n").count("─" * 39) == 2 and "─" * 40 not in after  # drawn for the new width


def test_commands_on_the_screen(oma, screen):
    (folder(oma) / "c.ail").write_text('module c\n-- Review some code.\nexport pure func cmd_review(a: { text: string }) -> string = "Review ${a.text} closely"\n')
    s = screen([{"say": "reviewed"}, {"say": "fresh"}])
    assert "extension c loaded" in s.now()
    s.type("/help").enter().wait("/review  Review some code.")
    other = oma.sessions()[0].parent / "9999999999999.jsonl"  # a newer session in the same folder
    other.write_text(oma.sessions()[0].read_text())
    s.type("/review it").enter().wait("reviewed").rest()
    assert users(s.stub) == ["Review it closely"] and "Review it" not in other.read_text()
    assert s.all().count("extension c loaded") == 1
    other.unlink()
    s.type("/new").enter().wait("A new session.")
    s.type("/model other").enter().wait("next message goes to other")
    s.type("/model ollama:stub").enter().rest()
    s.type("hi").enter().wait("fresh")
    assert users(s.stub) == ["hi"] and s.stub.seen[-1]["messages"][0]["role"] == "system" and len(oma.sessions()) == 2
    assert s.type("/quit").enter().close() == 0


def test_resume_shows_the_conversation(oma, screen):
    assert oma([{"say": "old answer"}], "old question") == 0
    s = screen([{"say": "fresh reply"}], "--resume").wait("old answer")
    assert "> old question" in s.now()
    s.type("more").enter().wait("fresh reply")
    assert users(s.stub) == ["old question", "more"]


def test_failures_are_shown(oma, screen):
    s = screen([{"status": 401}, {"say": "good"}])
    s.type("go").enter().wait("This run failed.")
    s.type("again").enter().wait("good")


def test_model_text_cannot_draw(oma, screen):
    s = screen([{"tools": [["bash", {"command": "printf '\\033[2J\\033]0;title\\007x'"}]]}, {"say": "a\x1b[2Jb\x1b]0;t\x07"}])
    s.type("go").enter().wait("a[2Jb").rest()
    assert "> go" in s.now() and s.term.title == ""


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
    out, err = p.communicate("one\n", timeout=60)
    assert out == "hi\n" and "\x1b" not in out + err

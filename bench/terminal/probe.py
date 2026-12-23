#!/usr/bin/env python3
"""Drives the terminal probes in a real pseudo-terminal against a local fake model. No model, no cost.

    python3 bench/terminal/probe.py            # from the repository root; AILANG=/path/to/ailang to pick a build

Prints how long Esc takes to stop a reply, and what one unsupported key does to terminal input.
"""
import fcntl, json, os, pty, select, signal, struct, termios, threading, time
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AILANG = os.environ.get("AILANG", "ailang")
HERE = "bench/terminal"


def start(argv):
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 36, 110, 0, 0))
        os.execvp(argv[0], argv)
    return pid, fd


def read_until(fd, mark, seconds):
    out, end = b"", time.monotonic() + seconds
    while time.monotonic() < end and mark not in out:
        if select.select([fd], [], [], 0.005)[0]:
            try:
                new = os.read(fd, 65536)
            except OSError:
                break
            if not new:
                break
            out += new
    return out


def stop(pid, fd):
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
    os.waitpid(pid, 0)
    os.close(fd)


def esc(case):
    """Milliseconds from Esc to the probe reporting that it stopped."""
    program, caps, header_delay = case

    class Model(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            time.sleep(header_delay)
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for i in range(80):
                    self.wfile.write(f"data: {i}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(0.05)
            except OSError:
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = json.dumps(f"http://127.0.0.1:{server.server_port}/v1")
    pid, fd = start([AILANG, "run", "--caps", caps, "--process-allowlist", "ailang", "--stream-allow-http",
                     "--stream-allow-localhost", "--entry", "main", "--args-json", url, f"{HERE}/{program}.ail"])
    if b"[READY]" not in read_until(fd, b"[READY]", 10):
        stop(pid, fd)
        return "never started"
    time.sleep(1)
    begun = time.monotonic()
    os.write(fd, b"\x1b")
    out = read_until(fd, b"[ESC-STOPPED", 6)
    took = (time.monotonic() - begun) * 1000
    stop(pid, fd)
    return f"{took:.0f} ms" if b"[ESC-STOPPED" in out else "never stopped"


def key(sent):
    pid, fd = start([AILANG, "run", "--caps", "IO", "--entry", "main", f"{HERE}/keys.ail"])
    if b"[READY]" not in read_until(fd, b"[READY]", 10):
        stop(pid, fd)
        return "never started"
    time.sleep(0.2)
    os.write(fd, sent)
    out = read_until(fd, b"[EXIT]", 1).decode(errors="replace")
    stop(pid, fd)
    errors = out.count("<ERR")
    return f"input dead: one key, {errors} failed reads" if errors > 1 else out.strip()


ESC = {
    "direct, reply streaming": ("direct_stream", "IO,Stream,Clock", 0),
    "direct, headers 3 s late": ("direct_stream", "IO,Stream,Clock", 3),
    "worker, reply streaming": ("worker_stream", "IO,Stream,Process", 0),
    "worker, headers 3 s late": ("worker_stream", "IO,Stream,Process", 3),
}
KEYS = {
    "up": b"\x1b[A", "ctrl-c": b"\x03", "emoji": "\U0001fa78".encode(), "ctrl-a": b"\x01", "ctrl-o": b"\x0f",
    "alt-enter": b"\x1b\r", "shift-enter (kitty)": b"\x1b[13;2u", "shift-tab": b"\x1b[Z",
    "ctrl-left": b"\x1b[1;5D", "bracketed paste": b"\x1b[200~ab\ncd\x1b[201~",
}

if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        for title, cases, run in (("Esc stops the reply after", ESC, esc), ("Keys", KEYS, key)):
            print(title)
            for name, result in zip(cases, pool.map(run, cases.values())):
                print(f"  {name:26} {result}")

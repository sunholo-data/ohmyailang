"""Web pages and web search, through the real command, a scripted model and a web server on this machine."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from test_extensions import tools
from test_oma import oma  # noqa: F401  (the fixture)
from test_screen import screen  # noqa: F401  (the fixture)


@pytest.fixture
def web():
    class Web(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.headers.get("User-Agent") != "SunholoHome/1.0":  # a page on our own machine that visits every local server
                seen.append(self.headers.get("Authorization"))
            page = "<title>Home</title><nav>menu</nav><h1>Hi</h1><p><a href='/next'>next</a></p>" if self.command == "GET" else json.dumps({"results": [{"title": "T", "url": "https://a.b", "content": "words"}]})
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream" if "." in self.path else "text/html")
            self.end_headers()
            self.wfile.write(page.encode())

        do_POST = do_GET

    seen = []
    s = ThreadingHTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}", seen
    s.shutdown()


def offered(oma, *args, **env):
    assert oma([{"say": "ok"}], *args, "hi", **env) == 0, oma.err
    return [t for t in tools(oma) if t.startswith("web")]


def test_a_page_and_a_search(oma, web):
    url, seen = web
    calls = [["web_fetch", {"url": url}], ["web_search", {"query": "x"}], ["bash", {"command": "echo key:$EXA_API_KEY."}]]
    assert oma([{"tools": calls}, {"say": "ok"}], "hi", EXA_API_KEY="fake", WEB_SEARCH_URL=url) == 0, oma.err
    page, found, key = oma.results()
    assert page.endswith(f"Title: Home\n\n# Hi\n\n[next]({url}/next)") and found.endswith("[1] T\nhttps://a.b\nwords") and "key:." in key
    assert seen == [None, "Bearer fake"] and "> web_fetch" in oma.err and "Bearer" not in oma.err


def test_a_file_is_read_with_the_programs_oma_allows(oma, web):
    assert oma([{"tools": [["web_fetch", {"url": f"{web[0]}/letter.odt"}], ["web_fetch", {"url": f"{web[0]}/paper.pdf"}]]}, {"say": "ok"}], "hi", TMPDIR=str(oma.dir)) == 0, oma.err
    letter, paper = oma.results()
    assert "as odt" in letter and "as pdf" in paper and "allow" not in (letter + paper).lower()  # neither is a real file, but each was tried


def test_what_is_offered(oma):
    keys = {"EXA_API_KEY": "fake", "BRAVE_API_KEY": "fake"}
    assert offered(oma) == ["web_fetch"] and offered(oma, **keys) == ["web_fetch", "web_search"]
    assert offered(oma, "--search", "off", **keys) == ["web_fetch"] and offered(oma, "--no-web", **keys) == []
    assert oma([], "--search", "tavily", "hi", **keys) == 1 and "searching with tavily needs a key in TAVILY_API_KEY" in oma.err
    assert oma([{"tools": [["web_search", {"query": "x"}]]}, {"say": "ok"}], "hi") == 0 and oma.results()[0].startswith("error:")
    assert oma([{"tools": [["web_fetch", {"url": "http://127.0.0.1:1"}]]}, {"say": "ok"}], "--no-web", "hi") == 0 and oma.results()[0].startswith("error:")


def test_a_helper_has_the_same(oma):
    task = {"tools": [["task", {"tasks": [{"name": "a", "task": "look"}]}]]}
    assert oma([task, {"say": "found"}, {"say": "ok"}], "--search", "exa", "hi", EXA_API_KEY="fake", BRAVE_API_KEY="fake") == 0, oma.err
    assert {"web_fetch", "web_search"} <= set(tools(oma, 1))
    assert oma([task, {"say": "found"}, {"say": "ok"}], "--no-web", "hi") == 0 and "web_fetch" not in tools(oma, 1)


def test_on_the_screen(screen, web):
    s = screen([{"tools": [["web_fetch", {"url": web[0]}]]}, {"say": "It says Hi."}], "--search", "off")
    s.type("read it").enter().wait("web_fetch").wait("It says Hi.")

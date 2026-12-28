"""/login: signing in to an MCP server. How it works is tested in sunholo/mcp_login, whose fake service this uses."""
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

import pytest

from login_service import serve
from test_extensions import tools
from test_oma import oma  # noqa: F401  (a fixture)
from test_screen import ESC, screen  # noqa: F401  (a fixture)

ROOT = pathlib.Path(__file__).parent.parent
FAR = {"SSH_CONNECTION": "1.2.3.4 5 6.7.8.9 22"}


@pytest.fixture
def service(oma):
    st = serve()
    f = oma.home / ".oma/mcp.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"mcpServers": {"s": {"url": st.url}}}))
    return st


def follow(address):
    """Where a browser on another machine ends: an address that doesn't load."""
    stop = type("Stop", (urllib.request.HTTPRedirectHandler,), {"redirect_request": lambda *_: None})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.build_opener(stop).open(address)
    return e.value.headers["Location"]


def test_from_another_machine(oma, service):
    assert oma([{"say": "ok"}], "hi") == 0 and "/login s" in oma.err and not [t for t in tools(oma) if "mcp" in t]
    assert oma([], "/login", **FAR) == 1 and "You can sign in to: s." in oma.err
    assert oma([], "/login s", **FAR) == 1 and "/login s ADDRESS" in oma.err
    [address] = re.findall(r"^http\S+$", oma.err, re.M)
    assert oma([], "/login s http://127.0.0.1:1/callback?state=x&code=y", **FAR) == 1 and "not the answer to this login" in oma.err
    assert oma([], f"/login s {follow(address)}", **FAR) == 0 and "Signed in to s." in oma.err, oma.err
    assert oma([{"tools": [["mcp__s__who", {}]]}, {"say": "ok"}], "who am I?") == 0
    assert oma.results() == [f"you, with {next(iter(service.access))}"]
    assert service.asked["client_id"].startswith("client-")
    assert oma([], "/logout s") == 0 and "Forgot the login" in oma.err
    assert oma([{"say": "ok"}], "hi") == 0 and not [t for t in tools(oma) if "mcp" in t]


@pytest.fixture
def browser(tmp_path):
    def make(code):
        f = tmp_path / "browser"
        f.write_text(f"#!{sys.executable}\nimport sys, urllib.request\n{code}\n")
        f.chmod(0o755)
        return {"BROWSER": str(f)}
    return make


def test_on_the_screen(oma, service, screen, browser):
    s = screen([{"tools": [["mcp__s__who", {}]]}, {"say": "all good"}], **browser("urllib.request.urlopen(sys.argv[1]).read()"))
    s.type("/login s").enter().wait("Signed in to s.").rest()
    [address] = set(re.findall(rb"http://127[^\s\x1b]*code_challenge=[^\s\x1b]*", s.raw))
    assert len(address) > 200 and re.search(rb"state=[\w-]{43}$", address)  # longer than the screen is wide, and in one piece
    s.type("who am I?").enter().wait("all good")
    assert "you, with access-" in s.all()


def test_esc_stops_waiting(oma, service, screen, browser):
    s = screen([{"say": "still here"}], **browser(""))
    s.type("/login s").enter().wait("Waiting for the browser")
    port = int(re.search(rb"redirect_uri=http%3A%2F%2F127.0.0.1%3A(\d+)", s.raw)[1])

    def there():
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/callback?x=1", timeout=2)
            return True
        except OSError:
            return False
    s.wait(there)
    s.type(ESC).wait("Stopped.").wait(lambda: not there())
    s.type("hi").enter().wait("still here")


def test_the_page_about_oma():
    page = json.loads((ROOT / "docs/client.json").read_text())
    assert f'"{page["client_id"]}"' in (ROOT / "ohmyailang/main.ail").read_text()
    assert page["redirect_uris"] == ["http://127.0.0.1/callback", "http://localhost/callback"] and page["token_endpoint_auth_method"] == "none"

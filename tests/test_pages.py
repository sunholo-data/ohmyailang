"""The `show` tool puts a web page in front of the person, wherever they are, and never opens a browser itself."""
from test_ask import NO, call, results
from test_oma import oma  # noqa: F401
from test_screen import kinds, screen, tern  # noqa: F401


def show(page, **more):
    return ["show", {"page": page, **more}]


def test_tern_draws_the_page(oma, tern):
    (oma.dir / "my map#1.html").write_text("<h1>hi</h1>")
    s = tern([call(show("my map#1.html", title="A map")), {"say": "all good"}])
    s.type("go").enter().wait("all good").rest()
    web, = kinds(s, "web")
    assert web["url"].startswith("file:///") and web["url"].endswith("/my%20map%231.html") and web["title"] == "A map"
    assert "in the conversation" in results(s.stub)[0]


def test_elsewhere_the_person_gets_the_address(oma, screen):
    (oma.dir / "map.html").write_text("<h1>hi</h1>")
    s = screen([call(show("map.html")), {"say": "all good"}], columns=300)
    s.type("go").enter().wait("all good").rest()
    assert "file:///" in s.now() and "nothing was opened" in results(s.stub)[0]
    assert oma([call(show("map.html"), show("http://localhost:3000/")), {"say": "ok"}], "go") == 0
    assert "/map.html" in oma.err and "http://localhost:3000/" in oma.err


def test_only_pages_that_are_there(oma):
    (oma.dir / "a.txt").write_text("x")
    assert oma([call(show("no.html"), show("a.txt"), show(""), show("javascript:alert(1)"), show("file:///etc/passwd")), {"say": "ok"}], "go") == 0
    assert all(r.startswith("error:") for r in results(oma.stub)), results(oma.stub)


def test_with_ask_a_page_is_asked_about(oma):
    (oma.dir / "a.html").write_text("x")
    assert oma([call(show("a.html")), {"say": "ok"}], "--ask", "go") == 0 and results(oma.stub)[0].startswith(NO)

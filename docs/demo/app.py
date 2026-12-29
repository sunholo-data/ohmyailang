"""Makes docs/demo/app.png, for packages.html: an app of an MCP server, opened from the real `oma`. The model is a scripted one.

    npm install --prefix /tmp/apps @modelcontextprotocol/server-budget-allocator@2.2.0
    uvx --with pyte --with playwright python docs/demo/app.py /tmp/apps
"""
import pathlib
import re
import shutil
import sys
import tempfile

from playwright.sync_api import sync_playwright

from parts import Chat, server_file

SERVER = pathlib.Path(sys.argv[1]).resolve() / "node_modules/.bin/mcp-budget-allocator-server"

with tempfile.TemporaryDirectory(dir="/tmp", prefix="oma-", ignore_cleanup_errors=True) as tmp:
    chat = Chat(tmp, [{"tools": [["mcp__budget__get-budget-data", {}]]}, {"say": "Here is your budget.\n"}],
                before=lambda c: server_file(c, {"budget": {"command": shutil.which("node"), "args": [str(SERVER), "--stdio"]}}))
    chat.line("Plan the marketing budget with me.", until=lambda s: "/?k=" in s).rest(1)
    print(chat.take.now())
    url = re.search(r"http://127\.0\.0\.1:\d+/\?k=[\w-]+", chat.take.now())[0]
    with sync_playwright() as p:
        # The scale is Chrome's own: Playwright's doesn't reach a frame from another site, and the app would be drawn at half its size.
        page = p.chromium.launch(channel="chrome", args=["--force-device-scale-factor=2", "--window-size=700,860"]).new_context(no_viewport=True, color_scheme="dark").new_page()
        said = []
        page.on("console", lambda m: said.append(m.text) if m.type == "error" else None)
        page.goto(url)
        page.wait_for_timeout(2500)
        print(page.frames[-1].inner_text("body")[:600], "\nerrors:", said)
        page.screenshot(path=pathlib.Path(__file__).parent / "app.png")
    chat.take.end()

"""Makes the GIF for the README and the picture for shared links from the recordings. Needs Chrome and ffmpeg.

    uvx --with playwright python docs/demo/shots.py
"""
import pathlib
import subprocess
import tempfile

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PAGE = (HERE.parent / "index.html").as_uri()
FPS = 8

with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1180, "height": 1000}, reduced_motion="reduce")
    page.goto(PAGE)
    page.evaluate("document.fonts.ready")
    page.add_style_tag(content="#tabs,.under{display:none!important}.window{border-radius:0!important;box-shadow:none!important;width:980px}")
    page.evaluate("player.choose(1)")
    seconds = page.evaluate("player.length()")
    for i in range(int(seconds * FPS) + 1):
        page.evaluate(f"player.seek({i / FPS})")
        page.locator(".window").screenshot(path=f"{tmp}/{i:04}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", f"{tmp}/%04d.png", "-vf",
                    "tpad=stop_mode=clone:stop_duration=4,split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", HERE.parent.parent / "assets/demo.gif"], check=True)
    for n, name in ((2, "web"), (3, "helpers")):
        page.evaluate(f"player.choose({n})")
        page.locator(".window").screenshot(path=HERE.parent.parent / f"assets/{name}.png")
    card = browser.new_page(viewport={"width": 1200, "height": 630}, reduced_motion="reduce")
    card.goto(PAGE)
    card.evaluate("document.fonts.ready")
    card.evaluate("player.choose(1)")
    card.screenshot(path=HERE / "card.png")
    browser.close()

"""The website lists everything, in the right section, with something to look at."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).parent.parent
DOCS = ROOT / "docs"
LIST = (DOCS / "parts.js").read_text()
FRONT = (DOCS / "index.html").read_text()
RECORDED = json.loads((DOCS / "demo/parts.js").read_text().split("=", 1)[1].strip().rstrip(";"))
PICTURES = {"tern_surface": "tern-rich.png", "mcp_apps": "app.png"}


def groups():
    """Each section's id, its title and the packages in it."""
    shown = LIST.split("window.ALSO")[0]
    return [(i, title, re.findall(r"^    \['(\w+)'", body, re.M)) for i, title, body in re.findall(r"\{ id: '(\w+)', title: '([^']+)', parts: \[\n(.*?)\n  \] \}", shown, re.S)]


def test_every_package_oma_uses_is_listed():
    used = set(re.findall(r'^"sunholo/(\w+)"', (ROOT / "ailang.toml").read_text(), re.M))
    listed = re.findall(r"^    \['(\w+)'|^  \['(\w+)'", LIST, re.M)
    names = [a or b for a, b in listed]
    assert used and not used - set(names), f"not in docs/parts.js: {used - set(names)}"
    assert len(names) == len(set(names))


def test_every_package_has_something_to_look_at():
    names = [n for _, _, ns in groups() for n in ns] + re.findall(r"\['(\w+)', '[^']*'\]\],", LIST)
    assert "describe_harness" in names
    missing = [n for n in names if n not in RECORDED and not (DOCS / "demo" / PICTURES.get(n, "-")).is_file()]
    assert not missing, f"no recording of {missing}: docs/demo/record NAME"


def test_the_front_page_has_the_same_sections_and_leads_to_every_package():
    does = FRONT.split('id="does"')[1].split("</section>")[0]
    kinds = re.findall(r'<div class="kind" id="(\w+)">\s*<h3>([^<]+)</h3>(.*?)(?=<div class="kind"|$)', does, re.S)
    assert [(i, t) for i, t, _ in kinds if i != "limits"] == [(i, t) for i, t, _ in groups()]
    for (i, _, body), (_, _, names) in zip(kinds, groups()):
        linked = set(re.findall(r'packages\.html#(\w+)', body))
        assert set(names) <= linked, f"the front page's section {i} has no link to {set(names) - linked}"
        assert all("packages.html#" in card for card in body.split("<h4>")[1:]), f"a feature in {i} has no link to a demo"


def test_links_inside_the_website_lead_somewhere():
    places = {n for _, _, ns in groups() for n in ns} | {"describe_harness", "also"} | {i for i, _, _ in groups()}
    assert not set(re.findall(r'packages\.html#(\w+)', FRONT)) - places
    for page in ("index.html", "packages.html"):
        for link in re.findall(r'href="([\w./-]+\.html)', (DOCS / page).read_text()):
            assert (DOCS / link).is_file(), f"{page} links to {link}"

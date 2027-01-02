"""docs/news.js, which the website's "What's new" page is made from: dates in order, and every recording is there."""
import json
import pathlib
import re

DOCS = pathlib.Path(__file__).parent.parent / "docs"


def test_news_is_in_order_and_its_recordings_exist():
    news = (DOCS / "news.js").read_text().split("window.NEXT")[0]
    entries = [line for line in news.splitlines() if line.startswith("  { date: ")]
    dates = [re.match(r"  \{ date: '(\d{4}-\d\d-\d\d)', title: '", e)[1] for e in entries]
    assert dates and dates == sorted(dates, reverse=True)
    parts = json.loads((DOCS / "demo/parts.js").read_text().split("=", 1)[1].strip().rstrip(";"))
    missing = [d for d in re.findall(r"\bdemo: '(\w+)'", news) if "frames" not in parts.get(d, {})]
    assert not missing, f"no recording of {missing}"

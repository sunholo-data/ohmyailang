"""The README's list of packages matches ailang.toml."""
import os
import pathlib
import subprocess

from stub_model import limit

ROOT = pathlib.Path(__file__).parent.parent


def test_readme_packages_match_ailang_toml():
    ailang = os.environ.get("OMA_AILANG", "ailang")
    r = subprocess.run(
        [ailang, "run", "--caps", "FS,IO", "--no-print", "--entry", "main", "tests/readme_packages.ail"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=limit(30),
    )
    assert r.returncode == 0, r.stdout + r.stderr

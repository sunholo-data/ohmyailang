"""Takes the pictures of `oma` in Tern: the real programs, answered by a scripted model. Needs Tern.

    uvx --with pyte --with pillow python docs/demo/tern.py
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

from PIL import Image

from record import CART, ROOT, Stub

FIXED = [
    {"tools": [["read", {"path": "cart.py"}]]},
    {"tools": [["edit", {"path": "cart.py", "old": 't += i["price"]', "new": 't += i["price"] * i["count"]'}]]},
    {"tools": [["bash", {"command": "python3 cart.py"}]]},
    {"say": "**Fixed.** `total` ignored the count, so three of an item cost the same as one.\n\n| case | before | after |\n|---|--:|--:|\n| 3 × 2.00 | 2 | 6 |\n| empty cart | 0 | 0 |\n\n- [x] The check in `cart.py` passes\n- [ ] No test for a *missing* count yet\n"},
]
RICH = [
    {"tools": [["read", {"path": "cart.py"}]]},
    {"say": """An order goes through four steps, and only one of them can fail:

```mermaid
flowchart LR
  A[Cart] --> B[Total]
  B --> C{Paid?}
  C -->|yes| D[Send]
  C -->|no| A
```

With discount $d$ on each item, the total is

$$T = \\sum_{i=1}^{n} p_i \\, q_i \\, (1 - d_i)$$

> [!TIP] Round once
> Round $T$ at the end, not each item. Rounding each of 200 items can be off by up to 1.00.

| step | file | risk |
|---|---|---|
| total | `cart.py` | low |
| payment | `pay.py` | high |
"""},
]
# name, height, what to type, the model's replies
SHOTS = [("tern-intro", 560, "", []), ("tern", 900, "cart.py fails its own check. Fix it.", FIXED), ("tern-rich", 860, "Explain how an order works, with a diagram.", RICH)]


def shoot(name, height, ask, script):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="oma-") as tmp:
        tmp = pathlib.Path(tmp).resolve()
        home, sock = tmp / "home", str(tmp / "s")
        work = home / "code/shop/cart"
        work.mkdir(parents=True)
        (work / "cart.py").write_text(CART)
        for shared in (".ailang/cache/registry", ".cache/ailang/compile"):
            (home / shared).parent.mkdir(parents=True)
            (home / shared).symlink_to(pathlib.Path.home() / shared)
        stub = Stub(script)
        (tmp / "env").write_text(f"export HOME={home} OMA_MODEL=gpt-demo OPENAI_API_KEY=fake ANTHROPIC_API_KEY=fake OMA_OPENAI_URL={stub.url}/v1\nunset ZDOTDIR; cd {work}; clear; {ROOT}/bin/oma\n")
        out = open(tmp / "log", "w")
        clean = {k: os.environ[k] for k in ("PATH", "HOME", "USER", "SHELL", "TMPDIR", "LANG") if k in os.environ}
        server = subprocess.Popen(["tern", "serve", "--control", sock, "--out", str(tmp / "shots")], cwd=work, stdout=out, stderr=out, env=clean)

        def ctl(*words):
            return subprocess.run(["tern", "ctl", "--control", sock, *map(str, words)], capture_output=True, text=True, timeout=20)

        def rest(seconds):
            end = time.time() + seconds
            while time.time() < end:
                ctl("wait", 500)
                time.sleep(0.3)
        try:
            for _ in range(50):
                if pathlib.Path(sock).exists():
                    break
                time.sleep(0.1)
            ctl("size", 1000, height); ctl("appearance", "dark"); ctl("ready")
            ctl("type", f'". {tmp}/env"'); ctl("key", "Enter")
            rest(5)
            if ask:
                ctl("type", f'"{ask}"'); ctl("key", "Enter")
                rest(7)
            print(ctl("shot", name).stdout.strip()[:200])
            ctl("key", "Control+d"); ctl("quit")
        finally:
            server.terminate()
            server.wait()
        picture = Image.open(next((tmp / "shots").rglob(f"{name}.png"))).convert("RGB")
        picture.resize((1400, picture.height * 1400 // picture.width), Image.LANCZOS).quantize(220).save(ROOT / f"docs/demo/{name}.png", optimize=True)


if __name__ == "__main__":
    for shot in SHOTS:
        if not sys.argv[1:] or shot[0] in sys.argv[1:]:
            shoot(*shot)

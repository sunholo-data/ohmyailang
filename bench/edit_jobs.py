"""Edit jobs made from real files: change a good file in one known way and say what to do.

Each job has exactly one right answer, the expected file, so no model or person judges it.
Python jobs use this machine's standard library; AILANG jobs use the files in AILANG_STD.
"""
import ast
import os
import random
import re
import sysconfig

PY = ["configparser", "statistics", "dataclasses", "heapq", "calendar", "zipfile/__init__"]
AIL = ["list", "json", "string", "stream"]
FLIPS = [(" == ", " != "), (" != ", " == "), (" < ", " >= "), (" > ", " <= "), (" + 1", " - 1"), (" - 1", " + 1"),
         (" and ", " or "), (" && ", " || "), (" is None", " is not None")]


def functions(text, python):
    """(name, first line, last line), from 0, last included. Only names that occur once."""
    lines = text.split("\n")
    if python:
        found = []
        def walk(node, prefix):
            for n in ast.iter_child_nodes(node):
                if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                    if isinstance(n, ast.FunctionDef):
                        found.append((prefix + n.name, min([n.lineno] + [d.lineno for d in n.decorator_list]) - 1, n.end_lineno - 1))
                    walk(n, prefix + n.name + ".")
        walk(ast.parse(text), "")
    else:
        starts = [(m.group(1), i) for i, l in enumerate(lines) if (m := re.match(r"(?:export )?(?:pure )?func (\w+)", l))]
        found = []
        for name, i in starts:
            j = i + 1
            while j < len(lines) and (lines[j].startswith((" ", "}", "\t")) or lines[j].startswith(("requires", "ensures", "tests", "{", "]"))):
                j += 1
            found.append((name, i, j - 1))
    names = [f[0] for f in found]
    return [f for f in found if names.count(f[0]) == 1]


def code_lines(lines, a, b):
    doc = False
    for i in range(a + 1, b + 1):
        s = lines[i].strip()
        if s.count('"""') == 1:
            doc = not doc
            continue
        if s and not doc and not s.startswith(("#", "--", '"', "'", ">>>")) and '"""' not in s:
            yield i


def flips(lines, fs, rng, count):
    """Break `count` operators in different functions. The expected file is the original."""
    out, told = list(lines), []
    for name, a, b in rng.sample(fs, len(fs)):
        spots = [(i, x, y) for i in code_lines(lines, a, b) for x, y in FLIPS
                 if lines[i].count(x) == 1 and "#" not in lines[i] and " -- " not in lines[i] and '"' not in lines[i] and "'" not in lines[i]]
        if not spots or any(name in t for t in told):
            continue
        i, x, y = rng.choice(spots)
        out[i] = lines[i].replace(x, y)
        told.append(f"In `{name}`, one `{y.strip()}` should be `{x.strip()}`: the line `{out[i].strip()}`.")
        if len(told) == count:
            return out, lines, "Fix these mistakes and change nothing else.\n- " + "\n- ".join(told)


def duplicate(lines, fs, rng):
    """Repeat a block of lines inside a function; the job is to remove the repeat."""
    for name, a, b in rng.sample(fs, len(fs)):
        if b - a > 25:
            i = rng.randrange(a + 8, b - 12)
            if lines[i].strip() and lines[i + 6].strip():
                return lines[:i + 7] + lines[i:], lines, f"In `{name}`, a block of 7 lines was pasted in twice, one copy straight after the other. The block starts with `{lines[i].strip()}`. Remove the extra copy and change nothing else."


def move(lines, fs, rng):
    """Two functions next to each other changed places."""
    pairs = [(f, g) for f, g in zip(fs, fs[1:]) if g[1] > f[2] and g[1] - f[2] < 4 and 8 < f[2] - f[1] < 60 and g[2] - g[1] > 3
             and all(not l.strip() for l in lines[f[2] + 1:g[1]])]
    if pairs:
        f, g = rng.choice(pairs)
        out = lines[:f[1]] + lines[g[1]:g[2] + 1] + lines[f[2] + 1:g[1]] + lines[f[1]:f[2] + 1] + lines[g[2] + 1:]
        return out, lines, f"Move the whole of `{f[0]}` so it comes directly before `{g[0]}` instead of directly after it, with its body unchanged. Change nothing else."


def wrap(lines, fs, rng):
    """Python only: indent a run of statements under a new `if`."""
    fs = [f for f in fs if 14 < f[2] - f[1] < 70]
    for name, a, b in rng.sample(fs, len(fs)):
        tree = ast.parse("\n".join(l[len(lines[a]) - len(lines[a].lstrip()):] for l in lines[a:b + 1])).body[0]
        body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
        if len(body) < 3:
            continue
        first, last = a + body[0].lineno - 1, a + body[-1].end_lineno - 1
        if last - first < 8 or any('"""' in l for l in lines[first:last + 1]):
            continue
        pad = re.match(r" *", lines[first]).group()
        want = lines[:first] + [pad + "if ENABLED:"] + [("    " + l if l.strip() else l) for l in lines[first:last + 1]] + lines[last + 1:]
        return lines, want, f"In `{name}`, put every statement after the docstring (if there is one), down to the end of the function, inside a single `if ENABLED:` block. ENABLED is defined elsewhere. Change nothing else."


def same(got, want, python):
    if python:
        try:
            return ast.dump(ast.parse(got)) == ast.dump(ast.parse(want))
        except (SyntaxError, ValueError):
            return False
    tidy = lambda t: [l.rstrip() for l in t.split("\n") if l.strip()]
    return tidy(got) == tidy(want)


def jobs():
    std = os.environ.get("AILANG_STD", os.path.expanduser("~/dev/sunholo-data/ailang/std"))
    out = []
    for python, names in ((True, PY), (False, AIL)):
        for name in names:
            path = f"{sysconfig.get_path('stdlib')}/{name}.py" if python else f"{std}/{name}.ail"
            text = open(path).read()
            lines, fs = text.split("\n"), functions(text, python)
            kinds = [("one-flip", lambda r: flips(lines, fs, r, 1)), ("three-flips", lambda r: flips(lines, fs, r, 3)),
                     ("duplicate", lambda r: duplicate(lines, fs, r)), ("move", lambda r: move(lines, fs, r))]
            if python:
                kinds.append(("wrap", lambda r: wrap(lines, fs, r)))
            for kind, make in kinds:
                rng = random.Random(f"{name}/{kind}")
                for _ in range(20):   # a change to comments only would not count
                    got = make(rng)
                    if got and not same("\n".join(got[0]), "\n".join(got[1]), python):
                        break
                else:
                    continue
                start, want = "\n".join(got[0]), "\n".join(got[1])
                file = name.replace("/__init__", "") + ".py" if python else f"std/{name}.ail"
                assert same(want, want, python), (name, kind)
                out.append({"id": f"{file.split('/')[-1]}:{kind}", "file": file, "kind": kind, "python": python, "start": start, "want": want, "task": got[2]})
    return out


if __name__ == "__main__":
    for j in jobs():
        print(f"{j['id']}  ({len(j['start'].splitlines())} lines)\n    " + j["task"].replace("\n", "\n    "))

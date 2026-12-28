"""A job too long for a small context: a library where some functions don't do what their docstring says.

Nothing but reading finds them: no test fails and no message points at them. Every function has a known right version,
so a run is marked by calling each function, with no model or person as judge.
"""
import json
import random
import re

MODULES = 18
EACH = 30
BUGS = [0] * 3 + [1] * 12 + [2] * 3   # how many in each module, shuffled
WORDS = ["harbor", "ledger", "signal", "parcel", "meadow", "carbon", "violet", "anchor", "copper", "lantern", "orchard", "pebble", "quartz", "ribbon", "saddle", "timber", "walnut", "zephyr"]
THINGS = ["readings", "orders", "samples", "entries", "scores", "weights", "visits", "tokens", "prices", "delays", "marks", "counts", "levels", "steps", "shifts", "ranks"]

ints = lambda r, lo=-20, hi=40, n=12: [r.randint(lo, hi) for _ in range(r.randint(0, n))]
words = lambda r, n=8: [r.choice(["Oak", "elm", "ash", "Fir", "yew", "oak", "Elm", "", "pine tree"]) for _ in range(r.randint(0, n))]
pairs = lambda r: [(r.choice("abcd"), r.randint(-9, 30)) for _ in range(r.randint(0, 9))]
text = lambda r: r.choice([" ", ", ", "-", "  "]).join(words(r))

# name, parameters, docstring, body, (right piece, wrong piece), arguments. @K, @J: numbers of the module's own. @T: a word.
T = [
 ("clamp", "@T, low, high", "Limit every value in @T to the range low to high, both included.\n\nIf low is above high, the two are swapped first.", "if low > high:\n    low, high = high, low\nout = []\nfor value in @T:\n    if value < low:\n        value = low\n    elif value > high:\n        value = high\n    out.append(value)\nreturn out", ("value = high", "value = high - 1"), lambda r: [ints(r), r.randint(-5, 20), r.randint(-5, 20)]),
 ("window_sums", "@T, size=@K", "Sum each run of `size` neighbouring values.\n\nThe result has len(@T) - size + 1 sums, or none if there are too few values.", "if size < 1 or len(@T) < size:\n    return []\ntotal = sum(@T[:size])\nout = [total]\nfor i in range(size, len(@T)):\n    total += @T[i] - @T[i - size]\n    out.append(total)\nreturn out", ("@T[i - size]", "@T[i - size + 1]"), lambda r: [ints(r, n=20), r.randint(1, 5)]),
 ("group_totals", "rows", "Add up the numbers for each key in (key, number) rows.\n\nNegative numbers are ignored. A key with only negative numbers is left out.", "totals = {}\nfor key, number in rows:\n    if number < 0:\n        continue\n    totals[key] = totals.get(key, 0) + number\nreturn totals", ("if number < 0:", "if number <= 0:"), lambda r: [[(k, 0 if v % 4 == 0 else v) for k, v in pairs(r)]]),
 ("top", "rows, limit=@K", "Return the `limit` rows with the largest numbers from (key, number) rows.\n\nLargest first. Rows with equal numbers are ordered by key, a before b.", "ordered = sorted(rows, key=lambda row: (-row[1], row[0]))\nresult = []\nfor row in ordered:\n    if len(result) == limit:\n        break\n    result.append(row)\nreturn result", ("(-row[1], row[0])", "-row[1]"), lambda r: [[(k, v % 4) for k, v in pairs(r)], r.randint(0, 6)]),
 ("normalise", "name", "Turn a name into a key.\n\nSpaces at the ends are dropped, letters are made small, and every run of\nspaces or hyphens inside becomes a single underscore.", "out = []\ngap = False\nfor char in name.strip().lower():\n    if char in ' -':\n        gap = True\n        continue\n    if gap and out:\n        out.append('_')\n    gap = False\n    out.append(char)\nreturn ''.join(out)", ("if char in ' -':", "if char in ' ':"), lambda r: [text(r)]),
 ("gaps", "@T", "Return the missing whole numbers between the smallest and largest of @T.\n\nThe result is in rising order and never holds a number that is in @T.", "if not @T:\n    return []\npresent = set(@T)\nmissing = []\nfor number in range(min(present), max(present)):\n    if number not in present:\n        missing.append(number)\nreturn missing", ("range(min(present), max(present))", "range(min(present), max(present) - 2)"), lambda r: [ints(r, 0, 25)]),
 ("running_max", "@T", "For each position, return the largest value seen so far, that one included.", "out = []\nbest = None\nfor value in @T:\n    if best is None or value > best:\n        best = value\n    out.append(best)\nreturn out", ("best = value\n    out.append(best)", "best = value\n    out.append(value)"), lambda r: [ints(r)]),
 ("split_batches", "@T, size=@K", "Cut @T into lists of `size` items, in order.\n\nThe last list may be shorter. A size below 1 is a ValueError.", "if size < 1:\n    raise ValueError('size must be at least 1')\nbatches = []\nstart = 0\nwhile start < len(@T):\n    batches.append(@T[start:start + size])\n    start += size\nreturn batches", ("while start < len(@T):", "while start + size <= len(@T):"), lambda r: [ints(r, n=15), r.randint(0, 5)]),
 ("fee", "amount", "Work out the fee for an amount in cents.\n\nThe fee is @K percent, rounded down to a whole cent, but never less than @J\ncents. An amount of zero or less has no fee.", "if amount <= 0:\n    return 0\nfee = amount * @K // 100\nif fee < @J:\n    fee = @J\nreturn fee", ("amount * @K // 100", "amount * @K // 100 + 1"), lambda r: [r.choice([0, -5, r.randint(1, 200), r.randint(1000, 90000)])]),
 ("merge", "first, second", "Merge two rising lists into one rising list, keeping values that repeat.", "out = []\ni = j = 0\nwhile i < len(first) and j < len(second):\n    if first[i] <= second[j]:\n        out.append(first[i])\n        i += 1\n    else:\n        out.append(second[j])\n        j += 1\nout.extend(first[i:])\nout.extend(second[j:])\nreturn out", ("out.extend(second[j:])", "out.extend(second[j + 1:])"), lambda r: [sorted(ints(r)), sorted(ints(r))]),
 ("count_changes", "@T", "Count how often a value differs from the one just before it.", "changes = 0\nfor i in range(1, len(@T)):\n    if @T[i] != @T[i - 1]:\n        changes += 1\nreturn changes", ("range(1, len(@T))", "range(2, len(@T))"), lambda r: [ints(r, 0, 2)]),
 ("first_repeat", "@T", "Return the first value that has already appeared earlier, or None.\n\n'First' means the repeat that comes soonest when reading from the left.", "seen = set()\nfor value in @T:\n    if value in seen:\n        return value\n    seen.add(value)\nreturn None", ("for value in @T:", "for value in reversed(@T):"), lambda r: [ints(r, 0, 9)]),
 ("parse_pairs", "line", "Read 'a=1; b=2' into a dictionary of text values.\n\nParts without '=' are skipped. Only the first '=' in a part separates, so a\nvalue may hold more of them. If a name comes twice, the last one counts.", "result = {}\nfor part in line.split(';'):\n    if '=' not in part:\n        continue\n    name, value = part.split('=', 1)\n    result[name.strip()] = value.strip()\nreturn result", ("result[name.strip()] = value.strip()", "result.setdefault(name.strip(), value.strip())"), lambda r: ["; ".join(r.choice(["a=1", "b = 2", "c=x=y", "a=9", "zz", " b=7 "]) for _ in range(r.randint(0, 6)))]),
 ("trim_mean", "@T, cut=1", "Average @T after dropping the `cut` smallest and `cut` largest values.\n\nReturns None if nothing would be left.", "if cut < 0 or len(@T) <= 2 * cut:\n    return None\nkept = sorted(@T)[cut:len(@T) - cut]\nreturn round(sum(kept) / len(kept), 6)", ("[cut:len(@T) - cut]", "[cut:]"), lambda r: [ints(r), r.randint(0, 3)]),
 ("retry_delays", "attempts", "List the seconds to wait before each new attempt.\n\nThe first wait is @K. Each one doubles the last, up to a limit of @J times the\nfirst wait.", "delays = []\nwait = @K\nlimit = @K * @J\nfor _ in range(attempts):\n    delays.append(wait)\n    wait = min(wait * 2, limit)\nreturn delays", ("limit = @K * @J", "limit = @K + @J"), lambda r: [r.randint(0, 9)]),
 ("rotate", "@T, places", "Move every item `places` to the right, wrapping round at the end.\n\nA negative number moves to the left. An empty list stays empty.", "if not @T:\n    return []\nshift = places % len(@T)\nif shift == 0:\n    return list(@T)\nreturn @T[-shift:] + @T[:-shift]", ("@T[-shift:] + @T[:-shift]", "@T[shift:] + @T[:shift]"), lambda r: [ints(r), r.randint(-9, 9)]),
 ("overlap", "a, b", "Return the part two (start, end) spans share, or None if they share nothing.\n\nThe end is not part of a span, so spans that only touch share nothing.", "start = max(a[0], b[0])\nend = min(a[1], b[1])\nif start >= end:\n    return None\nreturn (start, end)", ("if start >= end:", "if start > end:"), lambda r: [(lambda s, k, m, n: ((s, s + k), (s + m, s + m + n)))(r.randint(0, 5), r.randint(1, 4), r.randint(0, 5), r.randint(1, 4))]),
 ("wrap", "line, width=@K0", "Break a line into rows of at most `width` characters, at spaces.\n\nA word longer than `width` gets a row of its own and is not cut.", "rows = []\nrow = ''\nfor word in line.split():\n    if not row:\n        row = word\n    elif len(row) + 1 + len(word) <= width:\n        row += ' ' + word\n    else:\n        rows.append(row)\n        row = word\nif row:\n    rows.append(row)\nreturn rows", ("len(row) + 1 + len(word) <= width", "len(row) + len(word) <= width"), lambda r: [text(r) + " " + text(r), r.randint(3, 14)]),
 ("dedupe", "names", "Drop names that repeat, ignoring the difference between big and small letters.\n\nThe first spelling is kept, and the order stays the same.", "seen = set()\nout = []\nfor name in names:\n    key = name.lower()\n    if key in seen:\n        continue\n    seen.add(key)\n    out.append(name)\nreturn out", ("out.append(name)", "out.append(key)"), lambda r: [words(r)]),
 ("grade", "score", "Give the grade for a score from 0 to 100.\n\n'A' from 90, 'B' from 75, 'C' from 5@K, and 'D' below that. A score outside 0\nto 100 is a ValueError.", "if score < 0 or score > 100:\n    raise ValueError('score must be 0 to 100')\nif score >= 90:\n    return 'A'\nif score >= 75:\n    return 'B'\nif score >= 5@K:\n    return 'C'\nreturn 'D'", ("if score >= 75:", "if score > 75:"), lambda r: [r.choice([-1, 0, 50, 74, 75, 76, 89, 90, 100, 101, r.randint(50, 60)])]),
 ("transpose", "rows", "Turn rows into columns.\n\nShort rows are filled with None, so every column has one item for each row.", "width = 0\nfor row in rows:\n    width = max(width, len(row))\ncolumns = []\nfor x in range(width):\n    column = []\n    for row in rows:\n        column.append(row[x] if x < len(row) else None)\n    columns.append(column)\nreturn columns", ("width = max(width, len(row))", "width = len(row)"), lambda r: [[ints(r, n=4) for _ in range(r.randint(0, 4))]]),
 ("nearest", "@T, target", "Return the value closest to target, or None if there are no values.\n\nWhen two are equally close, the smaller one is returned.", "best = None\nfor value in sorted(@T):\n    if best is None or abs(value - target) < abs(best - target):\n        best = value\nreturn best", ("< abs(best - target)", "<= abs(best - target)"), lambda r: [ints(r, 0, 12), r.randint(0, 12)]),
 ("encode_runs", "line", "Shorten repeated characters: 'aaab' becomes 'a3b'.\n\nA character that stands alone gets no number.", "out = []\ni = 0\nwhile i < len(line):\n    j = i\n    while j < len(line) and line[j] == line[i]:\n        j += 1\n    out.append(line[i])\n    if j - i > 1:\n        out.append(str(j - i))\n    i = j\nreturn ''.join(out)", ("if j - i > 1:", "if j - i > 2:"), lambda r: ["".join(r.choice("ab") * r.randint(1, 4) for _ in range(r.randint(0, 5)))]),
 ("stock_after", "start, moves", "Apply moves to a stock level and return the final level.\n\nA move that would take the level below zero is skipped, and later moves still\ncount.", "level = start\nfor move in moves:\n    if level + move < 0:\n        continue\n    level += move\nreturn level", ("        continue\n", "        break\n"), lambda r: [r.randint(0, 20), ints(r, -15, 9)]),
 ("longest_run", "@T", "Return the length of the longest stretch in which each value is larger than\nthe one before. An empty list gives 0.", "best = 0\nlength = 0\nprevious = None\nfor value in @T:\n    if previous is not None and value > previous:\n        length += 1\n    else:\n        length = 1\n    best = max(best, length)\n    previous = value\nreturn best", ("value > previous", "value >= previous"), lambda r: [ints(r, 0, 6)]),
 ("clock", "seconds", "Show a number of seconds as H:MM:SS.\n\nHours have no leading zero and may pass 24. Negative input is shown as 0:00:00.", "if seconds < 0:\n    seconds = 0\nhours, rest = divmod(seconds, 3600)\nminutes, left = divmod(rest, 60)\nreturn f'{hours}:{minutes:02d}:{left:02d}'", ("hours, rest = divmod(seconds, 3600)", "hours, rest = divmod(seconds % 86400, 3600)"), lambda r: [r.choice([-4, 0, 59, 3600, r.randint(0, 9999), r.randint(86400, 300000)])]),
 ("invert", "mapping", "Swap keys and values: each value leads to the sorted list of keys that had it.", "out = {}\nfor key in sorted(mapping):\n    value = mapping[key]\n    if value not in out:\n        out[value] = []\n    out[value].append(key)\nreturn out", ("for key in sorted(mapping):", "for key in mapping:"), lambda r: [dict((k, r.randint(0, 1)) for k in r.sample("abcdef", r.randint(0, 6)))]),
 ("discount", "price, quantity", "Return the total price in cents.\n\nFrom @K0 items on, @J percent is taken off the whole total. The result is\nrounded down.", "total = price * quantity\nif quantity >= @K0:\n    total = total * (100 - @J) // 100\nreturn total", ("if quantity >= @K0:", "if quantity > @K0:"), lambda r: [r.randint(100, 999), r.choice([1, 9, 10, 11, 20, 30, 40, 50, 60, 70, 80, 90, 99])]),
 ("balance_ok", "line", "Say whether the brackets ( ) and [ ] in a line are properly paired and nested.\n\nOther characters don't matter.", "stack = []\nmatch = {')': '(', ']': '['}\nfor char in line:\n    if char in '([':\n        stack.append(char)\n    elif char in ')]':\n        if not stack or stack.pop() != match[char]:\n            return False\nreturn not stack", ("return not stack", "return True"), lambda r: ["".join(r.choice(["(", ")", "[", "]", "()", "[x]"]) for _ in range(r.randint(0, 5)))]),
 ("percentile", "@T, share", "Return the smallest value with at least `share` percent of @T at or below it.\n\nReturns None for no values. `share` is above 0 and at most 100.", "if not @T:\n    return None\nordered = sorted(@T)\nneeded = -(-len(ordered) * share // 100)\nreturn ordered[needed - 1]", ("-(-len(ordered) * share // 100)", "max(1, len(ordered) * share // 100)"), lambda r: [ints(r), r.randint(1, 100)]),
]

TASK = """This folder has a small Python library in lib/. In some functions the code does not do what the docstring says. The docstrings are right.

Read every function in every file in lib/ and compare its code with its docstring. Fix the code of each one that is wrong. Change nothing else. There are no tests, and a file can have none, one or several mistakes.

When all files are done, write REPORT.md with one line for each function you fixed, as file.function (for example ledger.fee), and nothing else."""


def job(seed):
    """The files to start with, the right ones, and the names of the wrong functions."""
    r = random.Random(seed)
    bugs = r.sample(BUGS, len(BUGS))
    kinds = r.sample(range(len(T)), len(T))   # so that no kind of mistake comes twice before each came once
    start, right, wrong = {}, {}, []
    for module, n in zip(WORDS[:MODULES], bugs):
        bad = {kinds.pop() for _ in range(n)}
        good_parts, start_parts = [], []
        for i in r.sample(range(len(T)), EACH):
            name, params, doc, body, (a, b), _ = T[i]
            thing, k, j = r.choice(THINGS), str(r.randint(2, 9)), str(r.randint(3, 9))
            full = lambda body: re.sub(r"@([TKJ])", lambda m: {"T": thing, "K": k, "J": j}[m[1]],
                                       f"def {name}({params}):\n    \"\"\"" + doc.replace("\n", "\n    ").replace("\n    \n", "\n\n") + "\n    \"\"\"\n" + "\n".join("    " + l for l in body.split("\n")) + "\n")
            assert body.count(a) == 1, (name, body.count(a))
            good_parts.append(full(body))
            start_parts.append(full(body.replace(a, b)) if i in bad else full(body))
            if i in bad:
                wrong.append(f"{module}.{name}")
        head = f'"""Helpers for the {module} part."""\n\n\n'
        right[module], start[module] = (head + "\n\n".join(p) for p in (good_parts, start_parts))
    return start, right, sorted(wrong)


def cases(name):
    r = random.Random(name)
    make = next(t[5] for t in T if t[0] == name)
    out = []
    for _ in range(60):
        a = make(r)
        out.append(a[0] if name == "overlap" else a)
    return out


# Runs in a process of its own, because it runs code the model changed.
MARK = r'''
import copy, json, sys, types
given = json.load(sys.stdin)
def results(source, name, cases):
    m = types.ModuleType("m")
    try:
        exec(source, m.__dict__)
    except Exception as e:
        return "broken"
    out = []
    for a in cases:
        try:
            out.append(repr(getattr(m, name)(*copy.deepcopy(a))))
        except Exception as e:
            out.append(type(e).__name__)
    return out
print(json.dumps([f"{mod}.{name}" for mod, right in given["right"].items() for name, cases in given["cases"].items()
                  if results(right, name, cases) != results(given["now"].get(mod, ""), name, cases)]))
'''


def to_mark(right, now):
    """What MARK reads. It prints the functions that don't do what they should."""
    return json.dumps({"right": right, "now": now, "cases": {t[0]: cases(t[0]) for t in T}})


if __name__ == "__main__":
    import subprocess, sys
    for seed in range(1, 6):
        start, right, wrong = job(seed)
        marked = lambda now: sorted(json.loads(subprocess.run([sys.executable, "-c", MARK], input=to_mark(right, now), capture_output=True, text=True, check=True).stdout))
        assert marked(right) == [] and marked(start) == wrong, (seed, set(marked(start)) ^ set(wrong))
        print(seed, len(wrong), "mistakes,", sum(map(len, start.values())), "characters; marked right")

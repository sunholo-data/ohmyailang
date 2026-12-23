# What each tactic did

A tactic becomes the default if it passes more jobs, or as many with at least 10% fewer output tokens.
That rule was set before the runs.

## Line edits (`--edit lines`) against exact-text edits: not the default

37 small editing jobs on Python and AILANG standard library files, 5 runs each way, December 2026.
A ratio below 1 means line edits used less. Ranges are 95%, resampled by job.

| | GPT-6 Luna | Claude Haiku 5.5 |
|---|---|---|
| Passed, text | 185 of 185 | 182 of 185 |
| Passed, lines | 184 of 185 | 182 of 185 |
| Output tokens | 0.84 (0.75 to 0.95) | 0.81 (0.71 to 0.94) |
| Cost | 0.99 (0.90 to 1.09) | 0.89 (0.80 to 0.99) |
| Time | 0.89 (0.82 to 0.97) | 0.77 (0.64 to 0.94) |
| Edits refused, text | 6 of 270 | 0 of 215 |
| Edits refused, lines | 14 of 203 | 28 of 179 |
| Spent | $0.60 | $0.65 |

**Decision:** `text` stays the default. Haiku meets the rule. Luna misses it by one run, which hit the
7-minute limit; we don't know why, and it counts as a failure. The output saving is real on both, but on
Luna it saves almost no money, because input is most of the bill.

**What to know before trusting this:**
- The jobs are easy, so they say little about which style makes fewer mistakes.
- That Luna run crashed the benchmark runner, so it is missing from `bench/results`. The ratios leave it out.
- Haiku often edited with shell commands and never used the edit tool: 60 text runs and 39 line runs.
- Line edits helped most where text repeats in the file (0.68 and 0.53), and not at all for moving code.

Repeat it with `bench/edit_bench.py`, and get the ratios with `bench/edit_stats.py MODEL`.

## Extensions: built, not compared

GPT-6 Luna was asked to add a tool to its own harness and use it. It did so in both tries. The first needed
one fix, because our instructions left out the imports; with those added, the next compiled first time.
Two tries show that it can work, not how often.

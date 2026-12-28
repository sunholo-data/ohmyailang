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

## A job too long for a small context: compaction and helpers

**28 December 2026, AILANG 1.6.4.** A made-up Python library: 18 files, 540 functions, about 55,000 tokens. In 18 functions the code does
not do what its docstring says, and only reading finds them. The model fixes them and lists them in a report. Hidden checks call every
function. Three runs of each kind, each on a different version of the job:

| | Mistakes fixed, of 54 | Cents a run | Seconds | Output tokens |
|---|---|---|---|---|
| Luna, alone, all of it fits | 46 | 1.9 | 32 | 3,900 |
| Luna, alone, limit of 24,000 tokens | 51 | 2.6 | 73 | 10,800 |
| Luna, asked to use helpers, limit of 24,000 | 53 | 3.0 | 53 | 13,000 |
| Haiku, alone, all of it fits | 54 | 6.3 | 92 | 19,600 |
| Haiku, alone, limit of 24,000 tokens | 54 | 3.2 | 125 | 28,000 |
| Haiku, asked to use helpers, limit of 24,000 | 54 | 4.7 | 110 | 38,500 |

Costs are the most each run can have cost. One Haiku run was stopped at the money limit, 10 cents, with all its fixes and its report made.

- **Compaction lost nothing that showed.** With old results left out and older parts summed up, both models did at least as well as with
  everything in view, and their reports were right.
- **Luna did better in smaller pieces,** with a summary or with helpers. Alone, it read everything in a few steps, wrote little, and missed 8 of 54.
  Three runs are too few to be sure.
- **For Haiku a small limit was cheaper.** Its price goes up five times for a request of more than 100,000 tokens, which two of the three
  runs without a small limit reached.
- **Helpers were not clearly better than compaction,** and are less tidy. In 3 of 6 runs the report named functions that had no
  mistake, and one of those left out 16 of the 18 fixed. One run broke 2 good functions. No run without helpers did either.
- **Both models use helpers without being asked on a job this size:** in all four runs where they could. On a small job neither did.

**The limit was not held.** With a limit of 24,000, the largest request in each run alone was 35,000 to 68,000 tokens. A result the model has not seen yet is never
left out, and both models read many files in one step. At a model's real limit such a request would be refused, and nothing could be
left out to save it.

**Changed since:** new results that take a conversation more than a quarter over the limit are now shortened. The model gets the start and
end of each and can ask for the rest. This is tested with a scripted model; the runs above were not repeated.

Again: `python3 bench/long_bench.py`. The data is in `bench/results/long-*.jsonl`.

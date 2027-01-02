# M-OHMYAILANG — a lab for harness tactics in AILANG

Which changes help a coding agent finish more jobs, and what do they cost? We build each tactic
so we can switch it off and run the same job both ways. A second question guides the design.
How much can a harness do in ordinary AILANG, and which decisions can we prove correct?

The [README](../../README.md) explains how to use `oma`. The [roadmap](https://github.com/sunholo-data/ohmyailang/issues/31)
sets the order of work. Each linked issue below gives the acceptance criteria. For a mission, check
the live labels and open pull requests first. Pick only an open `mission:ready` issue without an open
PR and skip anything marked `needs:person`, `needs:package` or `needs:ailang`.

## Every change people can see is on the website

[The website](https://www.sunholo.com/ohmyailang/) is where features are reviewed. A change that people can see is not done until, in the
same pull request:

1. `docs/index.html` has it under "What it does", in the section where somebody would look for it, with a link to its demo. Change the
   feature that is there if it grew, and add one only if it is new. Write for somebody who doesn't know the code.
2. A new package is in `docs/parts.js`, in the section with the same name, and has a demo in `docs/demo/demos.ail`.
3. The README says how to use it.

`docs/demo/record NAME` makes a recording. It needs macOS for now. If a change needs one and you can't make it, say which in the
pull request. `tests/test_website.py` fails if a package isn't listed or has nothing to look at, or if the two pages have
different sections. Fixes that nobody would notice, and changes to tests, need none of this.

## How the harness fits together

The [loop](../../ohmyailang/loop.ail) saves the conversation as JSON lines. A separate worker
reads it for each model call. Stopping that process cancels a call while the terminal stays
responsive. On resume, the loop supplies a result for any interrupted tool call so the provider
receives a complete exchange.

The harness owns the prompts and the loop. Reusable parts live in
[packages shared with the starter harness](../../README.md#build-your-own-harness).
[Policy](../../ohmyailang/policy.ail) keeps the step limit, retry delays and limit on consecutive
stream stops pure so Z3 can check their contracts.

| Area | What works today |
|---|---|
| Editing | [File tools](../../README.md#what-it-does) check AILANG edits and verify contracts. Exact text remains the default. Tagged line edits (`--edit lines`) saved output tokens but fell short of the [adoption rule](../../docs/TACTICS.md). |
| Extensions | [Hooks and session tools](../../README.md#extensions) let a rule interrupt a streamed reply and let the model write its own tools with `--own-tools`. [look.ail](../../extensions/look.ail) exports `look` for signatures and `callers` for direct callers. |
| Access | [Permissions](../../README.md#asking-first) let people review calls and remember choices. [Process capabilities](../../README.md#what-limits-it) separate model calls from command execution. An allowed shell command still runs as the user. |
| Sources and output | [Skills](../../README.md#skills), [MCP servers and apps](../../README.md#mcp-servers), [web search and fetching](../../README.md#the-web), and [document reading and writing](../../README.md#documents) extend the basic tools. |
| Sessions | [Undo, redo and `/rewind`](../../README.md#undo) let a person restore files or branch from an earlier message. [Compaction, recall, handoff, replay and usage](../../README.md#long-conversations) manage context and measure its cost. |
| Parallel work | [Helpers](../../README.md#helpers) have separate conversations in the same folder. [Background jobs](../../README.md#background-jobs) let the conversation continue while commands or helpers run. |
| Interfaces | [The terminal and Tern](../../README.md#the-screen), [ACP for editors](../../README.md#in-an-editor-or-driven-by-another-program) and [AG-UI for web apps](../../README.md#in-a-web-app) expose runs, [tasks and questions](../../README.md#the-to-do-list-and-questions). |

Run [`./check.sh`](../../check.sh) for type checks, inline tests, proofs and end-to-end tests
with a scripted model. The [original design notes](https://github.com/sunholo-data/ohmyailang/blob/8b478ef1b3a1d542dd9b28aee682e6aa5de9cfa8/design_docs/planned/m-ohmyailang.md)
record the early probes and implementation trade-offs.

## Open work

| Area | Issues |
|---|---|
| Tests and documentation | [Speed up the full checks](https://github.com/sunholo-data/ohmyailang/issues/9), [test and document `callers`](https://github.com/sunholo-data/ohmyailang/issues/10), [complete the README package list](https://github.com/sunholo-data/ohmyailang/issues/11) |
| Context | [Choose the Ollama cloud limit](https://github.com/sunholo-data/ohmyailang/issues/14), [handle conversations dominated by long user messages](https://github.com/sunholo-data/ohmyailang/issues/18) |
| Interfaces | [Clickable answers in Tern](https://github.com/sunholo-data/ohmyailang/issues/15), [native Tern task and helper displays](https://github.com/sunholo-data/ohmyailang/issues/16), [show permission choices for command chains on the website](https://github.com/sunholo-data/ohmyailang/issues/17), [accept pictures over ACP](https://github.com/sunholo-data/ohmyailang/issues/19) |
| Hands-on checks | [Try the screen, remote pages, login and a full World session](https://github.com/sunholo-data/ohmyailang/issues/20), [exercise features with real models](https://github.com/sunholo-data/ohmyailang/issues/21) |
| Starter harness | [Add permissions](https://github.com/sunholo-data/ohmyailang/issues/26) and [model-written tools](https://github.com/sunholo-data/ohmyailang/issues/27) |
| AILANG tooling | [Move Python tests to AILANG](https://github.com/sunholo-data/ohmyailang/issues/28), [ask the compiler for the expected type](https://github.com/sunholo-data/ohmyailang/issues/29), [improve startup and standalone distribution](https://github.com/sunholo-data/ohmyailang/issues/30) |

## How a tactic is judged

Agree on the cost and decision rule before calling real models. Change one thing at a time.
Pair runs on the same model and jobs, with at least five runs per job and side. Choose jobs
hard enough for failures to distinguish the approaches. Record passes, output tokens, steps,
cost and refused edits where applicable. A tactic earns the default if it passes more jobs or
ties with at least 10% fewer output tokens. Publish results, including losses, in
[the comparison log](../../docs/TACTICS.md).

### Open comparisons

- [Compaction and helpers](https://github.com/sunholo-data/ohmyailang/issues/22).
  The earlier runs exceeded the artificial context limit. Use a job larger than the model's
  real context and compare compaction alone with compaction plus helpers. Track peak request
  size and how often the model recalls old results.
- [Compiler information](https://github.com/sunholo-data/ohmyailang/issues/23).
  Give the model unfamiliar modules with and without the extension. Record whether it used
  the tools and how many tokens it read.
- [Stream rules](https://github.com/sunholo-data/ohmyailang/issues/24).
  Derive rules from observed AILANG mistakes. Compare writing jobs with and without the rules
  and count how often a rule interrupted correct work.

### Comparing AILANG World

[The World experiment](https://github.com/sunholo-data/ohmyailang/issues/25) separates the cost of
running tools through World from the benefit of giving the model different tools. Use an isolated
World instance and obtain approval for its sessions.

| Side | Tools the model sees | Who runs them |
|---|---|---|
| A | `oma` tools | `oma` |
| B | Identical `oma` tools | World |
| C | World tools including history, checkpoints and undo | World |

Compare B with A on edit jobs. The proposed tolerances are two percentage points in pass rate
and 25% in time. Compare C with B to see whether the extra tools help. Record which tools
the model actually calls and whether the jobs pass.

- **Damage** — Count changes outside the working folder. Include a sandboxed run as a control.
- **Recovery** — Interrupt jobs and measure how often they finish after resuming and how much work they repeat.
- **Explanation** — Ask a fresh model why a file changed. Compare accuracy and time against the evidence in `oma`'s own session file.

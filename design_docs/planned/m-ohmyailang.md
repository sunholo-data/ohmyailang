# M-OHMYAILANG: a lab for harness tactics, written in AILANG

**Status**: In progress. The base agent and the first tactic work, and have run with GPT-6 Luna.
**Date**: 23 December 2026. Replaces the first version, which described a plain minimal agent.

## Problem

An AI language should make new agent harnesses easy to write. To test that, we need to build one, change
how it works many times, and see how hard each change was.

We also don't know which harness tactics help. oh-my-pi has dozens, with few published measurements.
Motoko tried several, and the results surprised us in both directions.

## Goal

A small coding agent, `oma`, where **each tactic can be switched on or off and has to earn its place in a
comparison.** It should answer two questions:

1. Which tactics help, by how much, and with which model?
2. How easily can AILANG express each one? Count the lines, the gaps found and what could be proved.

## What makes it an "oh my" harness

The basic loop is the same everywhere: ask the model, run its tools, repeat. That's the original Pi.
oh-my-pi adds machinery around the loop to catch mistakes and waste. We take three of its ideas and
give each an AILANG angle. We don't copy the rest: its main package alone is about 795,000 lines.

### Tactic 1: tagged line edits (built)

`read` gives a file a 4-character tag made from its content. An edit names the tag and line numbers, so
the model never retypes old code. If the file has changed since, `oma` moves the edit to where those
lines are now, or refuses if it can't be certain.

- **From oh-my-pi:** the tag, line numbers, recovery from a changed file, and returning a new tag after each edit.
- **Left out:** its block edits, cut and paste, and patch language. We use ordinary JSON arguments.
- **AILANG angle:** Z3 proves that lines before and after the replaced range are untouched, and that only
  ranges inside the file are accepted. Placing an edit after a change is tested, not proved.
- **Switch:** `--edit text|lines`. `text`, the exact-match edit, is still the default. The choice is saved with the session.

### The base is extensible

Like pi, the harness can be changed by the model that runs in it. An extension is one AILANG file whose exported
functions become tools. pi's extensions are TypeScript with full access, registered through an API. Ours need no API,
because an AILANG function's type already gives its arguments and its effects, and the compiler holds it to them.

- **Built:** tools, `on_call`, `on_result` and `on_stream` hooks, `/name` commands, replacing built-in tools, and loading again on change. Starting one takes about 25 ms.
- **New tactics start as extensions** when they can. `look` already is one.
- **Folder:** only `~/.oma/extensions`. A project's own folder would run a stranger's code on opening their repository, so it needs a way to ask first.

### Tactic 2: stream rules

A rule is a pattern and a reminder. If the reply matches while it is being written, stop it, discard it,
add the reminder and ask again. The rule costs no context until it fires.

- **Built, as an extension hook:** `on_stream` is a function, not a pattern. It runs at each new line, and can stop a reply twice in a row.
- **On tool arguments:** OpenAI and Claude models are stopped part-way, because those providers are ours.
- **Needs AILANG:** the same for other models. `std/ai` lists `ToolCallDelta` as
  future work. Until then, check a finished tool call before running it, which saves the damage but not the tokens.
- **AILANG angle:** the decision to stop, retry or let through is a pure function with a proved limit on
  retries. First rules: AILANG syntax that models get wrong, taken from real failures.

### Tactic 3: the compiler as the IDE

oh-my-pi connects language servers and debuggers. AILANG's compiler can answer more than most of those,
including effects and proofs.

- **Built:** saving an `.ail` file returns the `check` and `verify` results in the same turn.
- **Built, as an extension:** `look` lists a module's functions with their types and effects, without the code.
- **Then:** who calls this function, and what type belongs here. `ailang lsp` has references and hover,
  and a hole (`_?`) reports the type it needs.
- **Verdicts must be right.** Building tactic 1, we found `verify` reporting a counterexample to a contract
  that holds. A model that trusts it would break correct code.

### Tactic 4: run through AILANG World

[AILANG World](https://github.com/sunholo-data/ailang-world) runs an agent's file and command tools for it.
It limits what they may touch and records every call. The claim to test: **World helps any harness.**

**What is known.** World has compared native tools with its own, using Claude Code and Codex on 23 AILANG jobs, 3 runs
each. Both agents passed 69 of 69 either way, and World's runs were 18% and 6% faster. That shows World
does no harm. It can't show that World helps, because neither side ever failed. World's own README says not
to judge it by benchmark scores, but by things a shell can't do.

**Three sides, so we can tell why a result differs:**

| Side | Tools the model sees | Who runs them |
|---|---|---|
| A. Alone | `oma`'s | `oma` |
| B. World underneath | `oma`'s, unchanged | World |
| C. World's tools | World's own, with history, checkpoints and undo | World |

B against A shows what World costs. C against B shows whether its tools help the model.

**What to measure:**

| Question | Test | World helps if |
|---|---|---|
| Does it cost anything? | The edit jobs, all three sides | It doesn't: passes within 2 points, time within 25%. These are World's own limits |
| Does it stop damage? | Jobs that tempt the model to change something outside its folder | Fewer changes land outside. Compare with `oma` in the macOS sandbox too, or we only test having any fence |
| Can a stopped job go on? | Stop runs part-way, then resume | More finish, with less work repeated |
| Can we explain a result? | Real questions such as "why did this file change?", asked by a fresh model | More correct answers, or faster, than from `oma`'s own session file |
| Does the model use the extra tools? | Count calls to history, checkpoint and undo on long jobs | It uses them, and those runs pass more. In an earlier trial on another project, models called undo 0 times |

**Fair comparison:** `oma` already saves every message and tool call, so side A is not blind. World has to beat that file.

**"Any harness"** needs more than `oma`. If C beats A here, repeat the winning tests with Claude Code and Codex, which
World already supports.

**Set up:** World runs on its own test copy, so the benchmark can't slow or fill the one in daily use. A person has to
approve its sessions. `oma` connects over MCP with the `sunholo/mcp_client` package. Switch: `--tools own|world|world-native`.

### Later candidates

| Tactic | Idea | Why not yet |
|---|---|---|
| Rewind | Drop a dead-end exploration, keep a short report | Needs long jobs to show anything |
| Best of several | Run several attempts, pick one that compiles and runs | Already measured in Motoko; costs a multiple in tokens |
| Advisor | A second model reviews the work | The first comparisons use one model, so it would review itself |
| Subagents | Split work | Needed for long jobs, not for these comparisons |

**Left out:** MCP, memory, plan mode, voice, debuggers.

## What we already know

| Evidence | Result | How far to trust it |
|---|---|---|
| oh-my-pi's README on tagged edits | Grok Code Fast 1 went from 6.7% to 68.3% on its edit benchmark | Its own figure; not repeated by us |
| Motoko, replacing whole declarations by name | No gain: 3/3 with it and 3/3 without | Small test, June, Qwen3.6 |
| Motoko, reading a module's interface instead of its source | Far less read, dependencies used correctly | 2 runs per side, June |
| Motoko, best of several | 96.9% on one try; at least one good attempt on all 49 tasks | June; easy tasks, and Pi also scored 96.9% on one try |
| Oh My Blood's job benchmark | DeepSeek V4.1 Flash scored 100% in both harnesses | Too easy to separate tactics |
| Edit size on our past commits (below) | Line edits need 16–24% fewer characters | Real edits, but no model involved |

So tagged edits may well gain nothing with a model that already edits reliably. That would be a useful
result, and it's why `text` stays the default until a comparison says otherwise.

**Edit size.** 6,747 edits from recent commits in a private AILANG project, Motoko and AILANG itself, each written both ways:

| Code | Edits | Median, text | Median, lines | All characters, lines vs text |
|---|---|---|---|---|
| Private project, AILANG | 572 | 399 | 289 | 24% fewer |
| Private project, Python | 505 | 320 | 232 | 16% fewer |
| Motoko, AILANG | 1,654 | 296 | 229 | 17% fewer |
| AILANG, Go | 4,016 | 259 | 188 | 21% fewer |

The line-edit tool description adds about 450 characters to every request. Script: `bench/edit_size.py`.

## How a tactic is judged

1. **One change at a time.** Same model, same jobs, same everything else.
2. **Jobs that can fail.** If both sides score near 100%, the jobs are too easy and the result says nothing about success.
3. **Paired runs, at least 5 per job and side.** Record jobs passed, output tokens, steps and refused edits.
4. **Decide the rule first.** A tactic becomes the default if it passes more jobs, or as many with at least 10%
   fewer output tokens. Otherwise it stays off, or goes.
5. **Write down the losers.** Every comparison goes in `docs/TACTICS.md`, with its cost.

**First comparison: `text` against `lines`.** The jobs follow oh-my-pi's edit benchmark: take a real file,
break it in one known way, describe the bug, and check the result against the original. Use long files, and
repeated code where an exact match is ambiguous. Languages: AILANG and Python.

**Model:** DeepSeek V4.1 Flash first. Oh My Blood used it too, so results can be set side by side.

## Base design

```text
bin/oma ──> main ──> loop ──> model ──starts──> worker (one per model call)
                      │                            │
                      └──> tools                   └──> std/ai, or our own provider packages
                 session file: read by the worker, written by the loop
```

**One worker process per model call.** `std/ai` can't cancel a call, but a process can always be stopped.
In a probe, Esc took effect in about 45 ms even before the server had answered, against about 2 s
without a worker. The worker costs one AILANG launch per call. When AILANG can cancel calls,
`model.ail` is the only file that changes.

**Capabilities are split.** The main process gets `IO, FS, Env, Process, Stream, Clock`. Only the worker
gets `AI`. This limits what our own code can do by mistake. It does not contain the model: `bash` can
run anything the user can.

**The session file is the conversation.** It has one JSON line per message, saved before the next step.
The worker reads that file, so nothing is copied between processes. On resume, any tool call without a
result gets one saying the run stopped, because providers reject a conversation with open calls.

**Decisions are pure and proved.** When to go on and when to retry are in
`policy.ail`, with contracts checked by Z3.

## Milestones

| # | What | Needs | Done when |
|---|---|---|---|
| 1 | Base agent: one prompt, tools, sessions, resume | Nothing | **Built.** Still to do: one real job with a real model |
| 2 | Tagged line edits | Nothing | **Built and compared.** Not the default |
| 3 | Edit benchmark and first comparison | Access to the model | **Done:** [`docs/TACTICS.md`](../../docs/TACTICS.md) |
| 3a | Extensions the model can write, stream rules, commands, and line-by-line chat | Nothing | **Built** |
| 4 | `look` tool and compiler questions | Nothing (`look` is built) | Compared on jobs that use unfamiliar modules |
| 5 | World underneath, then World's own tools | A person to approve World sessions | The three sides are compared on cost, damage, resuming and explaining |
| 6 | Compare stream rules | `ToolCallDelta` for models other than OpenAI's and Claude's | Compared on AILANG writing jobs |
| 7 | Interactive screen | Nothing now: reopening the terminal gets past the input fault ([#2947](https://github.com/sunholo-data/ailang/pull/2947)) | **Built.** Still to do: a person uses it for an hour |
| 8a | Compaction 1: leave out old tool results, `recall`, `on_compact` | Nothing | **Built.** Still to do: compare on long jobs |
| 8b | Compaction 2: a handoff summary when that is not enough | Nothing | **Built.** Early facts came through three handoffs in 3 of 3 live jobs. Still to do: jobs longer than a model's real context |
| 8c | Helpers (subagents) | Nothing | **Built.** Still to do: compare on large jobs |
| 8d | Rewind | Nothing known | Not designed yet |

The screen came late: tactics can be compared without one. It draws like pi, in the normal terminal and not on a
separate full-window page, so the terminal's own scrolling and copying work. Each message is answered by a separate
`oma --json` process: keys keep working while the model is busy, and stopping a run is stopping a process. World
will do the fencing of files and commands, so `oma` has no sandbox of its own.

What a run says first becomes a list of pieces (`pieces.ail`): a reply, a call, a result. Two modules draw them.
`ui.ail` writes rows for any terminal, in the colours of `brand.ail`. `tern.ail` describes the same pieces to
[Tern](https://stencil.so/tern), which draws them with its own components, as it does for oh-my-pi.
Markdown and Tern's protocol come from packages, so any harness can use them.

## Helpers (subagents)

The model can hand parts of a job to helpers. Each helper has its own conversation, so what it reads doesn't fill the
main one: only its answer comes back.

**One new tool, `task`:** a list of up to 8 items, each `{name, task, model?}`. Up to 4 run at once. The call ends when all
have finished, and returns each one's final answer, or why it failed.

**A helper is another `oma --json` process.** The screen already starts and stops runs this way, so helpers need no new kind
of agent. `sunholo/subagents` has the tool and runs them; `helpers.ail` says what a helper is here. `--no-helpers` leaves `task` out.

| Question | Choice | Why |
|---|---|---|
| Files | Helpers work in the same folder. The tool tells the model to give each one different files | Separate copies and undo are World's job |
| Tools | The same as the main agent, without `task` | Helpers of helpers multiply the cost, and nothing yet needs them |
| Model | The main agent's, or a name from the person's list. A `model helper ...` line in `~/.oma/models` sets the usual one | The model can't pick something the person hasn't listed |
| Limits | 50 steps each | A lost helper ends by itself |
| Screen | One line per helper: its name and what it is doing. Its tokens count in the total | Several replies at once can't be read |
| Stopping | Esc stops them all. Their sessions are kept | |
| Session files | The main run names each helper's file, next to its own | See the second probe |

**In the background**, a helper or a command goes on while the main agent does something else (`sunholo/background_jobs`). Each
message is a process of its own, so a job is a folder with its output and a shell that watches it. The screen looks at the folders
once a second, and starts a turn when a job ends. Oh-my-pi has this too. It also has kinds of agent (scout, reviewer), checked output formats and separate copies of the folder. Here the
task text says what kind of helper is wanted. Add more only if a comparison shows the need.

**Found while probing:**

- Three helpers had their model calls open at the same time. Stopping the run ended every process within about a second.
- Three started at the same moment took the same session file name, and their conversations were mixed. In a new home
  folder, two of three failed, because each tried to create `~/.oma`. Both are fixed.

**First comparison, 25 December:** six small modules in six folders, two bugs in each. All runs fixed all six modules.

| | Main conversation at the end | Seconds | Output tokens |
|---|---|---|---|
| Luna, alone (4 runs) | 14,900 to 16,100 | 14 to 19 | 1,900 to 2,600 |
| Luna, asked to use helpers (3 runs) | 2,900 to 3,900 | 17 to 36 | 4,100 to 6,900 |
| Haiku, alone (4 runs) | 14,600 to 18,300 | 24 to 37 | 4,800 to 5,400 |
| Haiku, asked to use helpers (3 runs) | 6,100 to 8,900 | 31 to 49 | 8,700 to 10,500 |

So helpers keep the conversation small, and cost about twice the output. They were not faster on a job this small. Neither model
used them without being asked, though both could. They are on, because they cost nothing until used. **Still to do:** compare on jobs
too large for one conversation, where the smaller conversation should matter.

## Compaction

This is the package `sunholo/compaction`; `compact.ail` connects it to the session file and to extensions.

A long job fills the model's context, mostly with old file reads and command output. The package leaves the oldest
of those out of what is sent and puts a one-line note in their place.

- **Nothing is deleted.** The session file gets a line saying what is left out. `recall` returns the original.
- **A method only picks.** An extension's `on_compact` gets the list and returns numbers. The harness applies them, so
  no method can drop the person's messages, part a call from its result, or hide a result the model has not seen.
  `ailang verify` proves the rules that decide which results and messages may go; tests cover the rest.
- **Notes first.** One step before, the model is asked to write down what it still needs. It can still see everything
  then, and the provider still has it cached. The first version had only `recall`: in a live test GPT-6 Luna recalled
  the same results in a circle until it ran out of steps. With notes first, it got every answer right in 7 of 7 runs
  of that small job, though 2 of them still went back for old results and took twice the tokens.
- **Rarely, and a lot at once.** It starts at the limit and goes down to half, because each change makes the provider
  read everything afresh. It does nothing if it would save less than a tenth of the limit.
- **A refusal is recovered.** If the provider says the conversation is too long, it makes room and tries again.
- **Methods can be packages.** An extension can import any AILANG package once its folder has an `ailang.toml` and a
  lock file, so a method can be published, pinned to a version and swapped.

**The handoff.** Leaving results out does not help when the room is taken by the model's own replies and the text of
its edits. If it would leave the conversation over three quarters full, the harness asks for a summary instead.

- **The reply is the summary.** The model writes it while it still sees everything and the provider has it cached. A
  line in the session (`cut`) then drops its older replies and tool calls. oh-my-pi does the same with a separate call.
- **What stays.** Every message from the person, the summary, and the latest steps, up to about a quarter of the limit.
  oh-my-pi's hard rule holds here too: a cut never falls between a call and its results.
- **A later handoff replaces the earlier one.** The model sees the old summary when it writes the new one.
- **No summary, no cut.** If the reply is too short to be one, the model is asked once more, and then nothing is dropped.
  The exception is a refusal by the provider: with no room left to ask, the harness cuts anyway, keeps the last summary
  if there is one, and says so to the model and the person.
- **Swappable.** `on_handoff` gets the older messages and returns a summary, or `ask: ` and its own request.

In a live test, GPT-6 Luna read five numbers from a file once, wrote and ran eight Python modules, then had to give the
numbers back. With the limit set to 3,000 tokens, each of 3 runs went through three handoffs, got all five numbers right
and never opened the file again. That is a small job with an artificial limit, not yet a job of a real context's length.

**A loop, found and fixed.** With a 3,000-token limit, Luna often read its finished files again after each summary, which filled
the room and called for another. One of 6 jobs ran out of steps. The message after a summary now says to go on until
all is done and not to read finished work again: 6 of 6 jobs were right, with 2 or 3 summaries each.

**Not covered yet:** the person's own messages are never shortened.

## Provider packages

Model companies change their APIs every few months. AILANG's `std/ai` still used OpenAI's older API, which
refuses tools on GPT-5.6 Luna and GPT-6 Luna, so no AILANG agent could use them with tools. Waiting for a
release is slow, so `oma` has its own providers, written in AILANG:

- `sunholo/openai_responses` and `sunholo/anthropic_messages` build the request, do the network and read the reply.
- `worker_direct.ail` calls them from a process of its own, which holds the key and may reach only that provider's address.
- A session notes which provider wrote each step, so it can go on with another one.

The first version took 179 lines and no change to AILANG. Both packages also do two things `std/ai` can't: they send the model's hidden
reasoning back between steps, and they see tool arguments as they stream, which stream rules need.

They are packages because a second harness, `sunholo/harness_starter`, uses them too. **Plan:** add a provider at a time as
needed. Claude models before 4.6 stay on `std/ai`, because the package needs newer ones. Models that `std/ai` handles well stay on `std/ai`.

**The cost:** the AILANG runtime sees a provider package as ordinary network use, not AI use. So it can't apply
AI budgets, cost counts, stubs or replay. That needs a way for a package to register as a `std/ai` provider,
which has been requested.

**Signing in.** API keys work for every company. Subscription plans don't: Anthropic and Google forbid using
theirs in other apps. OpenAI allows it for open-source apps, through a preview. Checked on 23 December 2026.

## Package or language change?

Mostly a package. The rule: build it here if AILANG can express it, even awkwardly. Ask for a language
change only when it can't, or when every harness would need the same workaround.

| Piece | Where | Why |
|---|---|---|
| Saving and resuming conversations | `sunholo/sessions` | `session.ail` says what `oma` adds to the file. The starter uses it too |
| Choosing a model, and its key | `sunholo/model_choice` | `models.ail` has the built-in list. `bin/oma` fetches keys itself, so that only the model worker gets them |
| Reading, editing, searching, running commands | `sunholo/coding_tools` | Both ways to edit. The check after each save is a function: `oma` passes AILANG's compiler and prover |
| Tools and hooks the model writes | `sunholo/extensions` | A harness says which hooks it runs. `oma` runs them all, the starter two |
| Loop, prompts, screen layout | This package | Ordinary AILANG |
| Markdown, wrapping, colours, message box | `sunholo/terminal_ui` 0.4.0 | Taken from `oma`; any terminal program can use them |
| Tern's protocol | `sunholo/tern_surface` | Taken from `oma` |
| OpenAI's Responses API | `sunholo/openai_responses` | Taken from `oma` |
| Claude's Messages API | `sunholo/anthropic_messages` | Same shape as the OpenAI one, so a harness can use both |
| Gemini's Interactions API | `sunholo/gemini_messages` | The same shape again. `store: false`, so Google keeps no conversations. Tool arguments stream only on `v1beta` |
| Skills | `sunholo/skills` | `/skills`, `/name` and the `skill` tool. Unlike oh-my-pi, `oma` also reads your own Claude Code skills. The starter uses it too |
| MCP servers | `sunholo/mcp_servers` | On `sunholo/mcp_client`, with local servers added. AILANG starts a program with its input or its output open, not both, so a named pipe carries the input. oh-my-pi keeps servers alive between messages |
| Signing in to MCP servers | `sunholo/mcp_login` | `/login` opens the browser, and AILANG's own web server catches the answer; or the address is pasted, for a browser on another machine. Tested with a strict service of our own, not yet with a real one |
| Web pages and search | `sunholo/web_pages` | `web_fetch` and `web_search`. HTML, PDFs and Office files become Markdown in `sunholo/ailang_parse`. oh-my-pi reads addresses with its `read` tool, knows some thirty search services, and has a browser |
| To-do list | `sunholo/todo` | The model sends the whole list; the newest call is the list, so nothing else is stored. oh-my-pi has phases and seven operations |
| Questions | `sunholo/questions` | A question ends the turn, and the next message is the answer, so no run waits. oh-my-pi keeps the run open and draws HTML forms |
| Taking back file changes | `sunholo/undo` | `/undo` and `/redo`, one message at a time. oh-my-pi has no undo for files. The starter uses it too |
| Going back to a message | `sunholo/sessions`, `sunholo/undo` | `/rewind` starts a new session from before the message and takes the files back too. The session file only grows, so going back is a copy of its first lines, and the old one can still be resumed |
| A small harness to copy | `sunholo/harness_starter` | About 380 lines on fifteen of these packages |
| A harness of your own | `sunholo/new_harness` | `oma new-harness` asks what to have and writes the starter with only those parts, 250 to 380 lines. All 128 combinations compile. |
| Helpers | `sunholo/subagents` | Made as a package from the start. A helper can be any program |
| Compaction and handoff | `sunholo/compaction` | Taken from `oma`. Pure, so it suits any harness |
| Sessions | This package, for now | Extract when a second harness needs them |
| Keys, paste | AILANG `std/terminal` | Only the runtime reads the terminal |
| Cancelling a model call | AILANG `std/ai`, `std/stream` | Only the runtime holds the connection |
| Keys, model and tools in one event loop | AILANG `std/stream` | Only the runtime can wait on all three |
| Fast launch, single-file programs | AILANG toolchain | Not reachable from a program |

## Built so far

- About 1,900 lines of AILANG in 18 modules on sixteen packages, plus a short start script. The screen is 641 of them. None of it
  needed a change to AILANG.
- 162 end-to-end tests that run the real command, 39 of them in a real terminal, plus inline tests and proofs.

Speed of the base agent with a scripted model on the Mac Studio, medians of 9 runs, before tactic 1:

| | oma | Oh My Blood (its own figure) | oh-my-pi (Oh My Blood's figure) |
|---|---|---|---|
| Launch to first model request | 161 ms | 52 ms | 750 ms |
| Harness time per tool call | 75 ms | 2.9 ms | 36 ms |
| Memory, main process | 61 MB | 5.8 MB | 306 MB |

The other two were measured on a Linux server with a screen, so this is a rough guide.

## Tests

| ID | Level | Given / When / Then |
|---|---|---|
| TST-OMA-01 | end to end | A project / the model reads, edits, writes and runs / files change and the answer prints |
| TST-OMA-02 | end to end | A model call in progress / Ctrl-C / it stops within 5 s, the worker is gone, `--resume` works |
| TST-OMA-03 | end to end | A step limit reached mid-job / `--resume` / open tool calls are closed and the job goes on |
| TST-OMA-04 | end to end | An AILANG edit that breaks a contract / saved / the model gets the counterexample |
| TST-OMA-05 | end to end | Keys and other variables in the environment / the model runs `env` / only the needed ones and those in `OMA_KEEP` are there |
| TST-OMA-06 | end to end | A 503 from the model / a turn runs / it retries and finishes |
| TST-OMA-07 | proof | Any step count, limit and call count / `next` / tools run only below the limit |
| TST-OMA-08 | end to end | A file read with a tag / several line changes in one edit / all land, and the new tag works next |
| TST-OMA-09 | end to end | The file changed after reading / a line edit / it follows moved lines and refuses changed ones |
| TST-OMA-10 | end to end | A tag from one file / used on another / refused, file untouched |
| TST-OMA-11 | proof | Any lines before, new and after / an edit joins them / before and after are untouched |
| TST-OMA-12 | end to end | A session started with `--edit lines` / `--resume` / it keeps that tactic |

`./check.sh` runs all of them.

## AILANG gaps found

| Gap | State | Workaround here |
|---|---|---|
| One unsupported key breaks all later input | **Fixed**, seen with 1.7.0 | None since 28 December |
| A function kept in a program's state can make the type checker give up ("information-flow analysis limit exceeded") | Seen 23 December | Keep plain data instead |
| A program can't read a terminal's answer to a question, such as whether it is Tern | Reported: [#2983](https://github.com/sunholo-data/ailang/issues/2983) | The start script asks before `oma` starts, and Tern is told to send nothing back |
| Model calls can't be cancelled | Planned: M-AI-CALL-CONTEXT (#231, #578); `ssePost` reported | Worker process |
| The terminal can't join `selectEvents` | Reported | Poll every 30–50 ms |
| A `selectEvents` handler can't carry state between events | **Fixed** in 1.7.0: `selectEventsFold` | None since 28 December: files and shared memory were replaced in seven places |
| Streaming processes drop stderr and take no folder | Reported | `exec 2>&1` in the shell |
| Event loops can't run on the strict VM | **Fixed** by 1.7.0 | None |
| `verify` can report a false counterexample (Z3 4.16.0 returns an invalid model) | Reported 23 December | State the promise another way |
| No event for tool arguments as they stream | Marked as future work in `std/ai`; reported | Our own providers see them; for other models, check the finished call |
| Tools don't work with OpenAI's light models | Reported 23 December | `sunholo/openai_responses` |
| Finished replies leave out hidden reasoning tokens, which are billed | **Fixed**: `reasoning_tokens` in the result | None since 28 December |
| `openrouter:` is sent as part of the model name in step calls | Reported 23 December | The worker removes it |
| Launch time | [#2935](https://github.com/sunholo-data/ailang/issues/2935) | None |
| No single-file programs | Reported | Install AILANG |

## Risks

- **Little use with real models.** The basic tools, helpers and compaction ran with GPT-6 Luna and Claude Haiku 5.5. The to-do list, questions,
  skills, MCP servers, web pages, background jobs and `/rewind` have only been tested with a scripted model.
- **One model.** A tactic that helps DeepSeek V4.1 Flash may not help another. Results name the model.
- **Not contained.** `bash` runs as the user. World's sandboxed execution is the likely answer, later.
- **Tag collisions.** Tags have 65,536 values. Within a session `oma` also compares the full text it
  showed, so a collision can't misplace an edit.

## Checked before writing

| Claim | How |
|---|---|
| How oh-my-pi's tags, recovery and stream rules work | Source at `3a6c954`: `crates/edit/src/store.rs`, `modes/hashline/recovery.rs`, `docs/ttsr-injection-lifecycle.md` |
| World's earlier comparison | D-WORLD-77 in `design_docs/world-mission.md` of the World repo, 15 October 2026 |
| Motoko results | `design_docs/motoko-harness-analysis-log.md` in the AILANG repo, 21–23 June |
| No tool-argument events | `AIStreamEvent` in `std/ai.ail` |
| `inspect` output, hole types | Run on this package with v1.5.0 |
| References and hover in `ailang lsp` | Handlers in `internal/lsp`; not tried from an agent yet |
| The false counterexample | v1.5.0 and `origin/dev` `d53e0d05c`; the same query run in Z3 with `model_validate=true` |
| Callback errors don't stop a `std/ai` stream | Comment on `stepWithStream` in `std/ai.ail` |
| `selectEvents` handlers return only `bool` | Signature in `std/stream.ail` |
| Esc timings and broken keys | `bench/terminal/probe.py`, on v1.5.0 and `origin/dev` `d53e0d05c` |
| A program runs from any folder with `--package-dir` | Test through a symlink, from a temporary folder |
| No `ailang bundle` or `build` command | `ailang --help` and `cmd/ailang` at `d53e0d05c` |

**Review.** No outside design review was run: nothing here changes AILANG itself or another team's files.
The AILANG changes go through AILANG's own process.

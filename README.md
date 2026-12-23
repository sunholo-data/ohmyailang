# Oh My AILANG

A small coding agent for the terminal, written only in [AILANG](https://ailang.sunholo.com). The model can
extend it while it runs: it writes a tool, the compiler checks it, and the next step can use it. It is also a
place to compare harness tactics, each with a switch. The command is `oma`.

> [!WARNING]
> `oma` runs the model's commands and edits files without asking first. Use it where you accept that.

**Status:** early. It has done small jobs with GPT-6 Luna, Claude Haiku 5.5 and free OpenRouter models. Chat is
plain lines of text; a full screen is [planned](design_docs/planned/m-ohmyailang.md).

```sh
export OMA_MODEL=...            # any model name AILANG knows; there is no default
bin/oma                         # chat; Ctrl-D ends
bin/oma "fix the failing test"  # one job
bin/oma --resume "now add one for the empty case"
```

Set the key for the provider you use:

| Model name | Key |
|---|---|
| `gpt-6-luna` | `OPENAI_API_KEY` |
| `claude-haiku-5-5` | `ANTHROPIC_API_KEY` |
| `openrouter:nvidia/nemotron-3.5-lightning:free` | `OPENROUTER_API_KEY` |

`-m MODEL` overrides `OMA_MODEL`, `--effort LEVEL` sets the reasoning effort, and `--max-steps N` limits
model calls (200 if left out). The answer goes to stdout; tool calls and token counts go to stderr. Exit
codes: 0 done, 1 failed, 2 stopped early.

`--edit lines` edits by line number instead of exact text. It writes 16 to 19% less output, but didn't earn the
default; see [what each tactic did](docs/TACTICS.md).

## Extensions

An extension is one AILANG file in `~/.oma/extensions`. Every function it exports is a tool:

```ailang
module count

import std/fs (readFile)
import std/list (length)
import std/string (split)

-- Count the lines in a file.
export func count_lines(a: { path: string }) -> string ! {FS} = show(length(split(readFile(a.path), "\n")))
```

There is nothing to register. The comment is the tool's description, the type gives its arguments, and `! {FS}`
is all it may touch: if the code used the network, it would not compile. Ask `oma` for a tool and it can write
one itself. Files are loaded again when they change, and a tool named like a built-in one replaces it.

Two names are hooks:

| Hook | Runs | Returns |
|---|---|---|
| `on_call(a: { tool: string, arguments: string })` | before each tool call | `""` to allow it, or why not |
| `on_result(a: { tool: string, arguments: string, result: string })` | after each tool call | what the model sees |

[`extensions/`](extensions) has two to try: `look.ail` lists the functions in AILANG code without reading it all, and
`careful.ail` refuses commands that throw work away. Load one with `-e extensions/look.ail`, or copy it into the folder.
`--no-extensions` starts without the folder.

Extensions don't get your model API keys. They are not a sandbox: the model can still run any shell command, and
can change or remove an extension.

## What it does

The model can `read`, `write`, `edit`, `bash`, `grep` and `glob`. After it changes an `.ail` file, the
result includes what `ailang check` says, and `ailang verify` if the file has contracts.

`AGENTS.md`, or else `CLAUDE.md`, is read from the current folder up to the repository root. Sessions are
saved in `~/.oma/sessions`. Commands don't see the model API keys in your environment.

Needs AILANG 1.3 or newer, `git`-style Unix tools (`sh`, `grep`, `find`), and Z3 for proofs.

## Work on it

`./check.sh` runs everything: types, inline tests, proofs and the end-to-end tests. No model is called.

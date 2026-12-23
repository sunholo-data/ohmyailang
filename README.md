# Oh My AILANG

A small coding agent for the terminal, written only in [AILANG](https://ailang.sunholo.com). The model can
extend it while it runs: it writes a tool, the compiler checks it, and the next step can use it. It is also a
place to compare harness tactics, each with a switch. The command is `oma`.

> [!WARNING]
> `oma` runs the model's commands and edits files without asking first. Use it where you accept that.

**Status:** early. It has done small jobs with GPT-6 Luna, Claude Haiku 5.5 and free OpenRouter models. See the
[design](design_docs/planned/m-ohmyailang.md) for what is next.

```sh
export OMA_MODEL=...            # any model name AILANG knows; there is no default
bin/oma                         # opens the screen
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

## The screen

Finished text goes into your terminal's own history, so scrolling, searching and copying work as usual. The input
box stays below it.

| Key | Does |
|---|---|
| Enter | Sends. While `oma` is working, the message waits its turn |
| `\` then Enter | Starts a new line. Pasted lines stay together |
| Esc or Ctrl-C | Stops the run and its model call. What had finished is kept |
| Up, Down | Earlier messages |
| Ctrl-D | Leaves; `oma --resume` goes on later |

Commands: `/help`, `/model NAME`, `/new`, `/quit`, and any from extensions.

`--plain` chats line by line instead, as does a pipe. `--json` prints one JSON event per line, which is what the
screen itself reads, so another program can show a run its own way.

Making the window narrower can leave a piece of the old input box in the history above.

A key AILANG doesn't know, such as Ctrl-A, is ignored, and anything typed in the same instant can be lost with it
([sunholo-data/ailang#2947](https://github.com/sunholo-data/ailang/pull/2947)).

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

Three names are hooks:

| Hook | Runs | Returns |
|---|---|---|
| `on_stream(a: { tool: string, text: string })` | at each new line of a reply, or of a tool's arguments | `""` to go on, or why to stop and start again |
| `on_call(a: { tool: string, arguments: string })` | before each tool call | `""` to allow it, or why not |
| `on_result(a: { tool: string, arguments: string, result: string })` | after each tool call | what the model sees |

With OpenAI models, `on_stream` sees tool arguments as they are written. With others it sees them when they are
finished, still before anything runs. A reply can be stopped twice in a row; the third goes through. Stopped
replies are billed, but the provider doesn't say for how much, so `oma` counts them separately.

A function named `cmd_review(a: { text: string })` is your command `/review`: what it returns is sent to the model.
`/help` lists commands.

[`extensions/`](extensions) has three to try: `look.ail` lists the functions in AILANG code without reading it all, and
`careful.ail` refuses commands that throw work away, and
`no_gaps.ail` stops a file being written with "rest of the code" where the code should be. Load one with `-e extensions/look.ail`, or copy it into the folder.
`--no-extensions` starts without the folder.

## What limits it

AILANG checks what each part may do, and refuses the rest:

| Part | May use | May not |
|---|---|---|
| The main program | files, `sh`, `grep`, `find` and `ailang` | reach the network or a model |
| The model worker | the network, for model calls only | run commands |
| An extension | the effects in its type | use anything else, or see your model API keys |

**`bash` is not limited.** A shell command from the model can do anything you can, including change files elsewhere,
use the network, or edit an extension. An extension with the `Process` effect can do the same. Limiting commands is
[AILANG World](https://github.com/sunholo-data/ailang-world)'s job; running `oma` through it is planned, not built.

## What it does

The model can `read`, `write`, `edit`, `bash`, `grep` and `glob`. After it changes an `.ail` file, the
result includes what `ailang check` says, and `ailang verify` if the file has contracts.

`AGENTS.md`, or else `CLAUDE.md`, is read from the current folder up to the repository root. Sessions are
saved in `~/.oma/sessions`. Commands don't see the model API keys in your environment.

Needs AILANG 1.3 or newer, `git`-style Unix tools (`sh`, `grep`, `find`), and Z3 for proofs.

## Work on it

`./check.sh` runs everything: types, inline tests, proofs and the end-to-end tests. No model is called.

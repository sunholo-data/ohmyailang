# Oh My AILANG

A small coding agent for the terminal, written only in [AILANG](https://ailang.sunholo.com). The model can
extend it while it runs: it writes a tool, the compiler checks it, and the next step can use it. It is also a
place to compare harness tactics, each with a switch. The command is `oma`.

![`oma` writes a tool, the compiler refuses it, `oma` corrects it, and then uses it](assets/demo.gif)

This is a real recording; only the model's replies are scripted. [`docs/demo`](docs/demo) has the program that makes it, in AILANG.
The website shows [each package `oma` is built from at work](https://www.sunholo.com/ohmyailang/packages.html).

> [!WARNING]
> `oma` runs the model's commands and edits files, inside the current folder or not, without asking first. Use it
> where you accept that, or have it [ask first](#asking-first) with `--ask`.

**Status:** early. It has done small jobs with GPT-6 Luna, Claude Haiku 5.5 and free OpenRouter models. Gemini is new: Flash-Lite has done a few small jobs. See the
[design](design_docs/planned/m-ohmyailang.md) for what is next.

```sh
bin/oma                         # opens the screen
bin/oma -m haiku                # with another model; oma --models lists them
bin/oma "fix the failing test"  # one job
bin/oma --resume "now add one for the empty case"
bin/oma --help                  # all flags (-h works too)
```

To have `oma` in every folder: `ln -s "$PWD/bin/oma" ~/.local/bin/oma`, or any other folder on your `PATH`.

## Models

| Name | Model | Key |
|---|---|---|
| `luna` | `gpt-6-luna` | `OPENAI_API_KEY` |
| `haiku` | `claude-haiku-5-5` | `ANTHROPIC_API_KEY` |
| `flash-lite` | `gemini-3.5-flash-lite` | `GEMINI_API_KEY` |
| | `vertex:gemini-3.5-flash-lite` | none: `gcloud auth application-default login`, and `GOOGLE_CLOUD_PROJECT` |
| `nemotron` | `openrouter:nvidia/nemotron-3.5-lightning:free` | `OPENROUTER_API_KEY` |

On the screen, Tab on an empty line goes to the next model you have a key for. `/model` lists them, `/model haiku` or `/model 2` switches, and `/effort low` sets how hard the model thinks.
You can switch in the middle of a conversation. On the command line, use `-m haiku` and `--effort low`. Any model name AILANG
knows works in place of a short name.

A resumed session goes on with the model it was using. A new one uses `OMA_MODEL` if you set it, or else your last `/model`
choice, or else the first model on the list that has a key.

To add your own, or to have a key fetched only when a model needs it, write `~/.oma/models`:

```
model deep  gpt-6-luna high
model local ollama:my-model
key ANTHROPIC_API_KEY op read -n "op://Vault/Item/credential"
```

A `key` line is a shell command that prints the key. `oma` runs it for each message to such a model, unless the key is already
set, and keeps the key from the commands the model runs.

`--max-steps N` limits model calls (200 if left out). The answer goes to stdout; tool calls and token counts go to stderr. Exit
codes: 0 done, 1 failed, 2 stopped early.

`--edit lines` edits by line number instead of exact text. It writes 16 to 19% less output, but didn't earn the
default; see [what each tactic did](docs/TACTICS.md).

## Skills

A skill is a folder with a `SKILL.md`: instructions for one kind of job. The model is told the names and descriptions, and opens one when
a job matches. `/skills` lists them, and `/name what to do` uses one directly. The files are the same as Claude Code's.

`oma` reads `~/.oma/skills`, `~/.agents/skills` and `~/.claude/skills`, then `.agents/skills` and `.claude/skills` in the project. Yours come
first, so a project can't replace one of them. The descriptions go to the model's provider with every message; many skills add
some thousands of tokens. `/context skills` shows how many each one adds and which folder it is from, and `--no-skills` leaves them out.

## MCP servers

`oma` can use the tools of [MCP](https://modelcontextprotocol.io) servers. List them in `~/.oma/mcp.json`, in the format other agents use:

```json
{ "mcpServers": {
  "files": { "command": "npx", "args": ["-y", "some-server"], "env": { "TOKEN": "${MY_TOKEN}" } },
  "web":   { "url": "https://example.com/mcp", "headers": { "Authorization": "Bearer ${WEB_TOKEN}" } }
} }
```

`/mcp` asks each server what it offers. A local server is started when one of its tools is first called, and again for each message, so it
doesn't remember the last one. One with more than 12 tools is shown to the model as a single tool. `--mcp FILE.json` adds a file, and
`--no-mcp` turns servers off.

A tool can also send you a card, as [A2UI](https://a2ui.org) 1.0. Tern draws it as one, other terminals show its text, and a web app on `oma --agui`
gets the data to draw it itself. In Tern its menus, switches, fields and buttons work: a button writes its message into the box, and
Enter sends it. In other terminals, type your answer.

Some tools answer with a small web page, an [MCP App](https://modelcontextprotocol.io/extensions/apps/overview). `oma` serves it on your machine and
shows its address; in Tern, ⌘-click opens it, over `tern remote` too. The page is shut off from everything but its own server and the public addresses
that server names. What it wants to say goes into your input box, and is sent only when you press Enter. The four newest apps stay open until you leave
`oma` or start a new session. Over plain `ssh`, forward the port in the address first.

`/login NAME` signs in to a remote server through your browser, and `/logout NAME` forgets it. If your browser is on another machine, as
over `ssh`, the page you end on doesn't load. Copy its address and type `/login NAME ADDRESS`. Logins are kept in `~/.oma/mcp/logins`, in
files only you can read, and renewed as needed. A service that knows only programs registered by hand, such as GitHub's, needs an id from it:
`"oauth": { "clientId": "...", "clientSecret": "${SECRET}", "callbackPort": 8765 }` beside `url`.

One server is there from the start: AILANG's own, so the model can look things up in its documentation, examples and standard library, and send the
AILANG team feedback if you ask it to. It is one tool, needs no login, and gets only what is looked up or reported. To turn it off, put
`"ailang": { "enabled": false }` in that file.

A server is a program someone else wrote, and it runs as you. A project's own `.mcp.json` is used only if you name it: `--mcp .mcp.json`.
Servers get none of your keys, or other variables of yours, unless `env` names them: `"env": { "GITHUB_TOKEN": "${GITHUB_TOKEN}" }`.

## The web

![A PDF read from the web](assets/web.png)

The model can read a web page: `web_fetch` gives it the main part as Markdown, and documents as [below](#documents). With a key for [Ollama](https://ollama.com), Brave, Exa or Tavily
in `OLLAMA_API_KEY`, `BRAVE_API_KEY`, `EXA_API_KEY` or `TAVILY_API_KEY`, it can search too. The first key it finds is used; `--search exa`
or `WEB_SEARCH=exa` chooses, and `off` turns searching off. `--no-web` turns off both.

A page can try to talk the model into something. The model is told that others wrote it, but nothing enforces that. Searches go to the
service you chose. Pages that a browser must draw first and pages behind a sign-in can't be read this way.

## Documents

`read` gives the model a PDF, Word, Excel, PowerPoint, OpenDocument, RTF or e-book file as Markdown, on your machine and without another model.
PDFs need [poppler](https://poppler.freedesktop.org) (`brew install poppler`).

Scanned pages and pictures of text are read too, if you have [uv](https://docs.astral.sh/uv). The first one makes uv fetch a small OCR program; it
gets none of your keys. `OMA_OCR=docling` uses [docling](https://github.com/docling-project/docling), which finds headings but is some GB,
slower, and may leave out a table that it takes for a picture. `OMA_OCR=off` turns this off.

Ask for a report, slides or a sheet and the model writes Markdown, which becomes a Word, PowerPoint, Excel or OpenDocument file, with pictures. Word
files come in the looks `minimal`, `modern` and `classic`, and slides in `paper`, `bold` and `midnight`. Name one, or give a file of your own to take
the look of. In a Word file that you have, the model can change words and leave all else as it is. It doesn't replace a document unless it says so
in its Markdown, and `/undo` brings back the old one.

## The to-do list and questions

When the model makes a web page, such as a chart or a map, or starts a server, it can show you the page. In Tern the page is drawn in
the conversation. Elsewhere you get its address. `oma` tells the model not to open a browser, as that would open on the machine `oma`
runs on. With `--ask` you are asked first.

On a longer job the model keeps a to-do list. The screen shows it while the job runs, and `/todo` shows it at any time.

When a decision is yours, the model can ask. The question ends its turn. Type the number of your choice, or answer in your own words.
In Tern, click a choice to fill the reply box. If the question allows several choices, click each one you want.
Click again to remove a choice. Press Enter to send. You can leave and answer later with `oma --resume`.
A command in a script, where nobody could answer, is never asked, and neither are helpers.
`--no-questions` turns them off.

## Undo

`/undo` puts back the files changed for your last message, helpers' changes included. Use it again to go one message further back;
`/redo` brings the changes back. If you had changed a file yourself since, that version is kept too, and `/redo` returns it. The
model is told what you took back.

What shell commands changed is not undone. `oma --resume /undo` works from the command line.

`/rewind` lists your messages. `/rewind 2` goes back to before the last but one: the model forgets what came after, the file changes made since
are taken back, and your message is in the input box again, to change and send. `/rewind 2 keep` leaves the files. Nothing is lost: the
old session stays as it was, and `/redo` brings the files back.

## Helpers

![Three helpers at work, and a to-do list](assets/helpers.png)

For a job with separate parts, the model can call `task` to hand them to helpers, up to four at a time. Each is another `oma`
with its own conversation, in the same folder. Only their answers come back, so the main conversation stays small. Ask for
them ("hand the folders out to helpers") or let the model decide. They cost more tokens in all.

They use the same model, or the one a `model helper ...` line in `~/.oma/models` names. The model can also pick another name from
your list for one of them. `--no-helpers` turns them off.

## Background jobs

A long test, a server or a helper can run while you and the model go on. The model starts it with its `background` tool, and it stays in
sight above the input box. When it ends, the model hears how, with the end of its output, and answers even if you haven't written anything.

`/jobs` lists them and `/jobs stop NAME` stops one. Esc stops the model's turn, not the jobs. They all stop when you leave
`oma`, also if it is killed. A background helper's tokens are not in the totals `oma` shows. `--no-background` turns this off, and
`oma "do this"` doesn't have it, since nobody would be there when a job ends.

## The screen

Finished text goes into your terminal's own history, so scrolling, searching and copying work as usual. The input
box stays below it.

Replies are drawn as Markdown while they are written: headings, lists, tables, code and diffs. Each tool call shows
what it may touch, the way AILANG writes it in a type: `! {FS}` for files, `! {Process}` for commands. The bottom line
says how full the conversation is.

Set `NO_COLOR=1` for no colours, or `COLORTERM=truecolor` if your terminal has exact colours but doesn't say so.

| Key | Does |
|---|---|
| Enter | Sends. While `oma` is working, the message waits its turn |
| `\` then Enter | Starts a new line. Pasted lines stay together |
| Esc or Ctrl-C | Stops the run and its model call. What had finished is kept |
| Up, Down | Earlier messages |
| Ctrl-D | Leaves; `oma --resume` goes on later |

Commands: `/help`, `/model`, `/effort`, `/new`, `/undo`, `/redo`, `/rewind`, `/context`, `/compact`, `/quit`, and any from extensions.

`--plain` chats line by line instead, as does a pipe. `--json` prints one JSON event per line, which is what the
screen itself reads, so another program can show a run its own way.

Making the window narrower can leave a piece of the old input box in the history above.

A key AILANG doesn't know, such as Ctrl-A, is ignored.

### In Tern

In [Tern](https://stencil.so/tern), `oma` hands the drawing over: Tern shows the conversation with its own components, such as
tool cards that open and close, highlighted code, and tables. You can click and
select in the message box. A question from `oma --ask` comes with buttons, and Tern shows whether `oma` is working, waiting for you or
finished. It is on by itself, over `ssh` too; `TERN_TSP=0` turns it off. Inside
tmux, screen or zellij you get the usual screen.

![An answer in Tern, with a flow chart, a formula, a tip and a table](docs/demo/tern-rich.png)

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

Five names are hooks:

| Hook | Runs | Returns |
|---|---|---|
| `on_stream(a: { tool: string, text: string })` | at each new line of a reply, or of a tool's arguments | `""` to go on, or why to stop and start again |
| `on_call(a: { tool: string, arguments: string })` | before each tool call | `""` to allow it, or why not |
| `on_result(a: { tool: string, arguments: string, result: string })` | after each tool call | what the model sees |
| `on_compact(a: { results: string, tokens: int, target: int })` | when the conversation is too long | the numbers of the old results to leave out |
| `on_handoff(a: { messages: string, tokens: int, target: int })` | when leaving results out is not enough | a summary of the older part, or `ask: ` and what to ask the model for |

With OpenAI, Claude and Gemini models, `on_stream` sees tool arguments as they are written. With others it sees them when they are
finished, still before anything runs. A reply can be stopped twice in a row; the third goes through. Stopped
replies are billed, but the provider doesn't say for how much, so `oma` counts them separately.

A function named `cmd_review(a: { text: string })` is your command `/review`: what it returns is sent to the model.
`/help` lists commands.

[`extensions/`](extensions) has four to try. In `look.ail`, `look` lists AILANG functions and their types without showing the code,
and `callers` finds the functions that directly call a named function, with their files and line numbers.
`careful.ail` refuses commands that throw work away, `no_gaps.ail` stops a file being written with "rest of the code"
where the code should be, and `keep_edits.ail` is another way to make room. Load one with `-e extensions/look.ail`, or copy it into the folder.
`--no-extensions` starts without the folder.

**Tools of its own.** With `--own-tools` the model makes tools whenever they help, without asking. They last for the session, are kept in
the project under `.oma/tools` (which git ignores), and can't replace other tools or be hooks. Each may touch only what you agreed to:
files in the project, unless you write `~/.oma/tools.toml`:

```toml
allowed_caps = ["FS", "Net"]
net_allow = ["api.example.com"]
timeout_ms = 20000

[budgets]
Net = 100
```

AILANG holds every run to it, whatever the tool says. If a tool needs more, it doesn't load, and the model hears why. `/keep NAME` moves a
tool to your extensions. There every session loads it, and these limits no longer hold for it, so read it first.
This limits the tools the model makes, not the model: with `bash` it can still do what you can, and even change that file.

**Extensions from packages.** An extension can import any AILANG package. Put an `ailang.toml` that names the package
in the extensions folder and run `ailang lock` there. The extension is then a few lines that pass the call on:

```ailang
module compact

import pkg/you/your_package/pick (pick)

export pure func on_compact(a: { results: string, target: int, tokens: int }) -> string = pick(a.results, a.target)
```

Add the file to use that way, remove it to go back to the built-in one.

## Long conversations

When a conversation gets long, `oma` asks the model to write down what it still needs. Then it leaves the oldest file reads and
command output out of what it sends, down to half. If the model writes no notes, it is asked once more and then for a summary, so
that nothing goes unrecorded.

How long is too long depends on the model. For a large model in Ollama's cloud it is 400,000 tokens, or three quarters of what the
model takes if that is less. A local Ollama model counts with its own `num_ctx`. For all others it is 100,000 tokens, because every
step sends the whole conversation again and some providers charge more for long ones. `--context` sets it yourself.

If that would still leave the conversation over three quarters full, `oma` asks the model for a summary instead: the
goal, what is done, what failed, decisions, and next steps. The summary then stands in for the model's older replies and
tool calls. The latest steps stay word for word.

Your messages and results the model hasn't seen yet always stay, whichever extension is in charge. The session file
keeps everything, and the model can `recall` an old result. If the provider says a conversation is too long, `oma` makes
room and tries again; if there is no room left to ask for a summary, it goes on without a new one and says so.

`/context` shows what the model is sent: the conversation, skills, tools, instructions and `oma`'s own words, and about how many tokens each is.
`/compact` leaves old results out now. For a local Ollama model without a `num_ctx` of its own, set `--context` below the size your server gives it.

Your own messages are never shortened, so a conversation made mostly of those can still run out of room.

**Going round in circles.** If the model spends 30 steps mostly rereading what it had been given before, without changing a file, `oma`
tells it so and asks for a first version of the work. After old results are left out, it also tells the model how many steps are used and which files it
changed. With `--own-tools`, it suggests a tool once the model has written 8 throwaway scripts. This comes from the
[`progress`](https://github.com/sunholo-data/ailang-packages/tree/main/packages/progress) package.

**Try a limit on a conversation you already had:**

```sh
oma replay                                      # the last one in this folder
oma replay --context 100000 --context 400000    # compare limits
oma replay SESSION.jsonl --events               # what happened at which step
```

It shows how many tokens each limit would have sent, and how much the model read again because it had been left out. No model is asked, so it
costs nothing, and it only reads. The model's replies stay as they were: it can't show what the model would have done instead.

**See what you used:**

```sh
oma usage                          # by day
oma usage --by model --here        # by model, in this folder only
oma usage --by month --from 2026-12-01
```

It adds up the tokens of every saved conversation, helpers included, and says about what they cost at list prices. A model whose price it doesn't
know gets a `?`. Put prices of your own in `~/.oma/prices`, one model on a line: `my-model 0.30 0.03 2.50` is dollars for a million tokens of input, cached
input and output. This comes from the [`usage`](https://github.com/sunholo-data/ailang-packages/tree/main/packages/usage) package.

Conversations are in `~/.oma/sessions`, one file each, with one JSON line for each thing that happened and when. `--session PATH` opens a specific file.

## In a web app

`oma --agui` does one run for an app that speaks [AG-UI](https://docs.ag-ui.com) 1.0. It reads the app's request from standard input and
prints the event stream, which is the body of the answer. Text, tool calls, helpers, the to-do list and token use all arrive as events. A question
from `oma` ends the run with an interrupt, and the app's next request has the answer.

Each thread of the app is a session in the current folder, so `oma --resume` takes it up in the terminal. `oma` does not serve HTTP itself: put a
small server in front that starts it for each request. Whoever can reach that server can run commands as you, so keep it private.

## In an editor, or driven by another program

`oma --acp` speaks the [Agent Client Protocol](https://agentclientprotocol.com), so an editor such as Zed can have `oma` in its agent panel, and
another program can give it work. The client sees the text, each tool call with its changes to files, the to-do list and token use, and can stop a turn.
In Zed's `settings.json`:

```json
{ "agent_servers": { "Oh My AILANG": { "type": "custom", "command": "oma", "args": ["--acp"] } } }
```

Other flags go in `args` too, such as `-m haiku`. The model's key has to be in the client's environment, or come from a
`key` line in `~/.oma/models`. With `--ask` too, the client
puts [`oma`'s questions](#asking-first) to you.

A session is one of the folder's own, so `oma --resume` takes it up in the terminal, and the client can open it again. MCP servers from the client
are used beside yours, and what they need to know is kept in a private folder that goes when `oma` ends.

**`--mcp-only`** is for a program with its own rules for what an agent may do. The model then gets no tools but those of the MCP servers it is given
(by the client, or with `--mcp`): no files, no `bash`, no web, no extensions or helpers, and none of your own servers.

## Asking first

With `--ask`, `oma` works freely where it can be held to limits, and asks you about the rest:

| Goes ahead | Asks you |
|---|---|
| Reading, searching and the web | Shell commands, in the background too |
| Changing files in the project | Changing files anywhere else, also through a link |
| Your extensions, and tools it makes with `--own-tools`: AILANG code with effects you agreed to | Tools of MCP servers |
| | Changing `.git`, `.mcp.json`, `.claude`, `.codex` or a loaded extension, which decide what runs later |

Answer `y` for this once, or `n`. Anything else is a no that the model hears: `use make instead`.

**To allow it for longer**, use the choices under the question. `←` makes it a word less exact and `→` puts the word back, Tab changes how long it lasts,
Enter then allows what is marked, and Esc goes back:

```
  exactly this   git push origin …  [git push …]   git …
  in this session  [in this project]  everywhere
```

- In a chain such as `git log | head -3`, each program has its own row, and `↑` and `↓` go from one to the next. You can allow all of `git` and still be asked about `head`.
- `git push …` is every command that begins with those words. In `git push && rm x`, `rm x` still needs your word.
- What hides another command, or writes to a file, can only be allowed exactly: `$(…)`, `> file`, loops and the like.
- `/permissions` lists what you allowed. `/permissions less 2` makes the second one less exact, and `/permissions drop 2` takes it back. What lasts
  longer than a session is in `~/.oma/allowed`, also what is for one project, so that a project can't bring its own.

**On and off.** Without `--ask`, `oma` asks about nothing. `/permissions on` and `/permissions off` change that from your next message on, and `/permissions on always`
makes asking the start of every new session, scripts too; `--no-ask` then turns it off for one.

**Your rules for Claude Code and Codex count too**, and `oma` never changes their files: those about commands and MCP tools in `~/.claude/settings.json`,
`.claude/settings.json`, `.claude/settings.local.json`, `~/.codex/rules` and `.codex/rules`. What any of them forbids is refused, whatever else allows it, also when `oma` doesn't ask.
What a project's own `.claude` files allow counts only if you told Claude Code that you trust the project, and never with `--own-tools`; its `.codex/rules` can only forbid.
Rules about files and the web are not used; `/permissions` says so if you have any that forbid something.

In Tern you can click the choices. The button then says what it allows: "Always allow git …, in this project". Helpers ask through you as well. Where nobody can answer, as in a script or a helper in the background, the answer is no.

This is a question and not a wall. A command you allow can do whatever you can, and a program in the project that `oma` changed freely runs as changed. A tool it made with
`--own-tools` may touch the whole project folder, so it can change `.git` in there without a question.

## What limits it

AILANG checks what each part may do, and refuses the rest:

| Part | May use | May not |
|---|---|---|
| The main program | files, `sh`, `grep`, `find`, `ailang` and the programs that read PDFs; the network, for web pages and MCP servers | call a model |
| The model worker | the network, for model calls only | run commands |
| An extension | the effects in its type | use anything else, or see your model API keys |

**The file tools are not kept to the current folder.** `read`, `write` and `edit` take any path you could open yourself. With `--ask`, changes
elsewhere need your word.

**`bash` is not limited.** A shell command from the model can do anything you can, including change files elsewhere,
use the network, or edit an extension. An extension with the `Process` effect can do the same.

**For strong containment there is [AILANG World](https://github.com/sunholo-data/ailang-world)**, in a company for example. It gives an agent only the tools
you grant, and keeps a record of what they did. `oma --acp --mcp-only` is made for it: the model has World's tools and no others. World's client can
start and drive `oma` this way; a whole World session has not been tried yet.

## What it does

The model can `read`, `write`, `edit`, `bash`, `grep` and `glob`. After it changes an `.ail` file, the
result includes what `ailang check` says, and `ailang verify` if the file has contracts.

For each new session, `oma` and its helpers read the first file they can open from `~/.oma/AGENTS.md`,
`~/.codex/AGENTS.md` and `~/.claude/CLAUDE.md`. Set `OMA_PERSONAL_INSTRUCTIONS=off` to skip this step.
Project instructions follow, from the repository root down to the current folder, using `AGENTS.md` or else
`CLAUDE.md` in each folder. Resuming a session keeps the instructions saved in `~/.oma/sessions`.

Commands, extensions and MCP servers get `PATH`, `HOME` and what compilers need of your environment, and nothing else, so none of your keys.
To give them more, name it: `OMA_KEEP="GH_TOKEN SSH_AUTH_SOCK"`. This is no sandbox: they can still read your files.

The first start downloads the AILANG packages `oma` is built on: [`a2ui`, `acp`, `agui`, `anthropic_messages`,
`background_jobs`, `coding_tools`, `compaction`, `context`, `documents`, `extensions`, `gemini_messages`, `mcp_apps`,
`mcp_servers`, `model_choice`, `new_harness`, `openai_responses`, `permissions`, `progress`, `promises`, `questions`, `replay`,
`sessions`, `skills`, `subagents`, `terminal_ui`, `tern_surface`, `todo`, `undo`, `usage`, `web_pages` and
`worker_rpc`](https://github.com/sunholo-data/ailang-packages#harness-packages). To build your own agent from them, see [below](#build-your-own-harness).

Needs AILANG 1.10 or newer, `git`-style Unix tools (`sh`, `grep`, `find`), and Z3 for proofs.

## Build your own harness

We are making AILANG a kit for harnesses: each part is a [package](https://github.com/sunholo-data/ailang-packages#harness-packages)
that plugs in and out. `oma` is made of them, and none of them knows about `oma`. To have one of your own:

```sh
oma new-harness                  # asks for a name, what it is for, and which parts to have
oma new-harness tidy --about "You tidy folders." --without web,mcp
./tidy/tidy                      # start it
```

**Or describe it.** Tell `oma` what you need, such as "Make me an agent that splits bills. The shares must always add up to the total." It writes a recipe, a folder that says what
the harness is, and builds it:

```
fair-recipe/harness.json      { "name": "fair", "about": "You split bills. ...", "can": [], "parts": [] }
fair-recipe/tools/split.ail   its tools, in AILANG
fair-recipe/promises.json     what it promises, and what holds each promise, if you like
```

You can build a recipe yourself too:

```sh
oma new-harness --from fair-recipe            # makes fair/, which runs without oma
oma new-harness --from fair-recipe --again    # after a change to the recipe
```

- **Its tools are tried first.** Each must pass its own tests, and Z3 looks for an input that breaks its contracts. If one fails, nothing is made, and the model is told which input did it.
- **Then someone else examines them.** A model can write tests that say little, so `oma` asks a fresh one that sees your words and the tools' names and arguments, but not the code. It makes up
  examples, they are run for real in a folder the tools can't leave, and the answers are marked as right, an honest refusal or wrong. If one is wrong, nothing is made. After a change there are new examples, so
  fitting the code to the old ones doesn't help. `NAME/EXAMINED.md` has what was tried. It costs about a cent with a small model. If an example gets you wrong, say so, and it writes others.
  Tools that run programs or use the network can't be examined yet, and are listed as such. The command below asks no model, so it examines nothing.
- **`can` is what it is able to do** with built-in tools: `read`, `write`, `run`. What you leave out isn't there, whatever its model is told. Its own tools may touch what their types say.
- **`parts`** are the questions `oma new-harness` asks: `permissions`, `documents`, `web`, `mcp`, `helpers`, `skills`, `todo`, `questions`, `undo`, `jobs` (commands in the background),
  `circles` (it is told when it goes in circles), `context` and `usage` (the commands `/context` and `/usage`). Background jobs are commands, so they need `run` in `can`. `model` is the one to start with.

Every harness has its `harness.json`, so you can share it, or start the next one from it. Read a recipe from somebody else before you build it: it is a program.

You get a folder with one AILANG file of 260 to 570 lines that is yours to change, and only the packages you chose. It is a
smaller agent than `oma`, made from [`harness_starter`](https://github.com/sunholo-data/ailang-packages/tree/main/packages/harness-starter),
without the full screen. The command is a package too:
[`new_harness`](https://github.com/sunholo-data/ailang-packages/tree/main/packages/new-harness).

[Motoko](https://github.com/arniwesth/motoko_agent) is another harness written in AILANG. It is a separate project with
its own extensions, and its session driver runs against a simulated world, so that failures can be replayed and checked.

## Work on it

`./check.sh` runs everything: types, inline tests, proofs and the end-to-end tests. No model is called.

# Extensions as a package

**Status:** built, 28 December 2026.

**Tried with real models in the starter:** GPT-6 Luna and Claude Haiku 5.5 each wrote a word-counting tool and used it, in about 20 seconds.
Luna's first two versions did not compile; it fixed them from the compiler's messages. `extensions/look.ail` works in both harnesses.
`extensions/keep_edits.ail` is not loaded by the starter, which says that it doesn't run `on_compact`.

**Found on the way:** after an extension ran out of time, `oma` finished its job but exited as failed
([AILANG #3008](https://github.com/sunholo-data/ailang/issues/3008)). The package works round it.

## Why

In `oma`, the model can write a tool while it works and use it in its next step. An extension is one AILANG file: each function it
exports is a tool, its type is the tool's schema, and its effects are all it may use. Any harness could offer this, but the code is
inside `oma`. `sunholo/harness_starter` can't be extended without editing it.

**Goal:** `sunholo/extensions`, used by `oma` and by the starter. An extension file works in both without change.

## What the code shows

`extensions.ail` is 286 lines and imports only two small text functions from the rest of `oma`. Four other modules call it. So the work is
not in untangling it, but in removing what it assumes about `oma`:

| It assumes | In the package |
|---|---|
| Seven kinds of hook, all of which run | The harness says which hooks it runs |
| The system prompt text describes `oma`'s hooks | Made from the hooks the harness runs, so the model is never told of one that does nothing |
| Which variables extensions get | A list the harness gives, such as `buildNames()` from `coding_tools`. They get no others |
| A crashed stream rule is printed by the extension code | Given back, so the harness decides how to show it |

Loading a file and calling a function each took about 10 ms here (AILANG 1.6.4, two small functions, median of 8).

## Design

| Module | Effects | What it has |
|---|---|---|
| `file` | none | A function's type to a tool schema, comments to descriptions, `/name` commands, which tool wins a name |
| `load` | `FS`, `Process` | `reload`, `changes`: read the folder, let the compiler check each changed file, say what is new or wrong |
| `run` | `FS`, `Process` | `call` for a tool, and one function for each way of running hooks |
| `guide` | none | The text for the system prompt |

**Hooks are values.** `{ name, type, about, limitMs }`. The package has the five that `oma` uses, and a harness passes the ones it runs:

- `on_call` refuses a tool call. If it crashes, the call is refused.
- `on_result` changes a result. If it crashes, the result stays, with a note.
- `on_stream` stops a reply. If it crashes, the reply goes on.
- `on_compact` and `on_handoff` pick and summarise. If they crash, the built-in way is used.

What happens after a crash is part of each hook's meaning, so the package decides it, not the harness.

**A hook the harness doesn't run is reported when the file loads:** "this harness does not run on_compact". Today a misspelt or
unsupported hook would quietly become a tool.

**Stays in `oma`:** the folder, when to reload, how things are shown, and connecting `on_compact` and `on_handoff` to `compaction`.

**The starter** gets `~/.harness/extensions`, tools, `on_call` and `on_result`. Not `on_stream`: it has no way to stop a reply.

## Safety

This moves code; it doesn't make extensions safer or less safe.

- The compiler holds an extension to the effects in its type, and it can't use `AI` or `Secret`, or see a variable the harness doesn't name.
- An extension with `Process` can do anything the person can. So can the model, through `bash`.
- Extensions load only from the person's own folder. A project's folder would run a stranger's code as soon as it was opened.
- `on_call` is a rule for a cooperating model, not a fence. AILANG World is meant for that.

## Decided

**Each harness has its own extensions folder.** The same file works in any of them, but a tool written for one harness doesn't appear in
another without being asked for. A person who wants to share can link the folders.

## Done when

- `oma`'s 26 extension tests pass, changed only where a hook is now reported.
- The starter's tests show a model writing a tool and using it in the same run, on both providers.
- One file runs in both harnesses: `extensions/look.ail`.
- Each deliberate fault in loading, calling and crashing is caught by a test.
- Luna and Haiku each write and use a small extension in the starter.

## Risks

- **It depends on what `ailang inspect` prints.** A type is read from its text. A change there breaks loading, so the package's tests
  must run on new AILANG versions. A structured type in that report would be better, and is worth asking AILANG for.
- **The prompt text gets longer with each hook.** It is sent with every request, though providers cache it.

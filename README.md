# Oh My AILANG

A small coding agent for the terminal, written only in [AILANG](https://ailang.sunholo.com), for trying out
harness tactics. Each tactic has a switch, so it can be compared with and without. The command is `oma`.

> [!WARNING]
> `oma` runs the model's commands and edits files without asking first. Use it where you accept that.

**Status:** the base agent works. It takes one prompt, does the job and prints the answer. It has only
been run against a scripted model so far. There is no interactive screen yet; see the
[design](design_docs/planned/m-ohmyailang.md).

```sh
export OMA_MODEL=...            # any model name AILANG knows; there is no default
bin/oma "fix the failing test"
bin/oma --resume "now add one for the empty case"
```

`-m MODEL` overrides `OMA_MODEL`, `--effort LEVEL` sets the reasoning effort, and `--max-steps N` limits
model calls (200 if left out). The answer goes to stdout; tool calls and token counts go to stderr. Exit
codes: 0 done, 1 failed, 2 stopped early.

`--edit lines` turns on the first tactic: edits by line number and file tag instead of exact text. It is
untested with a real model, so `text` is the default.

The model can `read`, `write`, `edit`, `bash`, `grep` and `glob`. After it changes an `.ail` file, the
result includes what `ailang check` says, and `ailang verify` if the file has contracts.

`AGENTS.md`, or else `CLAUDE.md`, is read from the current folder up to the repository root. Sessions are
saved in `~/.oma/sessions`. Commands don't see the model API keys in your environment.

Needs AILANG 1.3 or newer, `git`-style Unix tools (`sh`, `grep`, `find`), and Z3 for proofs.

## Work on it

`./check.sh` runs everything: types, inline tests, proofs and the end-to-end tests. No model is called.

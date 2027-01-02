---
name: make-harness
description: Make a new AI agent or harness (a program of its own, with its own instructions, parts and tools). Use when the person wants to build, compose or change one.
---
# Make a harness

You write a recipe, a folder that says what the harness is. `oma new-harness` holds its tools to their tests and proofs, and builds it.
What the person asked for: $ARGUMENTS

1. **Settle what it is for.** If something only the person knows would change the result, such as what it may touch, ask once. Otherwise choose, and say what you chose.
2. **Write `NAME-recipe/harness.json`:**

   ```json
   { "name": "counter", "about": "You count things in files. Use count_lines, and never count by eye.", "can": ["read"], "parts": ["todo"] }
   ```

   Only `name` is needed: small letters, digits and `-`. `about` is what its model is told it is. Write it with care: what it does, how it should work, and what it must not do.
   `"model": "haiku"` starts with that one; without it, the first with a key. `can` says which built-in tools there are: `read` (read, grep, glob), `write` (write, edit), `run` (bash).
   Leave out what it has no need for: with `["read"]` it can't change a file or run a command, whatever its model is told. Without `can` it has them all. Take only the `parts` it needs:

   | Part | What it adds |
   |---|---|
   | `permissions` | asks the person before a command runs or a file outside the project changes |
   | `documents` | reads PDFs, Office files and scans, and makes Office files |
   | `web` | reads web pages, and searches |
   | `mcp` | tools from MCP servers |
   | `helpers` | parts of a job done by helpers at the same time |
   | `skills` | folders with instructions for a kind of work |
   | `todo` | a to-do list it keeps |
   | `questions` | asks the person to choose |
   | `undo` | `/undo`, `/redo` and `/rewind` |
   | `jobs` | long commands run in the background while it chats; needs `run` in `can` |
   | `circles` | it is told when it keeps reading the same things and changes nothing: for long work |
   | `context` | `/context`, for the person: what fills the conversation |
   | `usage` | `/usage`, for the person: the tokens used and about what they cost |

   It always has a chat and saved conversations.
3. **Write down what it promises, before any code,** in `NAME-recipe/promises.json`. Take each promise from the person's own words, and say what holds it:

   ```json
   [
     { "promise": "The count is right",
       "examples": [{ "tool": "count_lines", "arguments": { "path": "a.txt" }, "files": { "a.txt": "one\n\ntwo\n" }, "says": "2 not empty" }] },
     { "promise": "It never changes a file", "without": ["write", "run"] },
     { "promise": "A share is never over 100%", "contracts": ["percent"] }
   ]
   ```

   - "Never", "always" and "at most" want a contract (`contracts` names functions whose `ensures` must be proved) or a limit (`without`: the harness has no such built-in tool).
   - Give a tool an example or two. Work out the answer from the files yourself, never by running the tool. More examples come when it is built, from someone who can't see your code.
   - If a promise can't be shown, leave it with nothing to hold it. It will say "not shown", and the person should know.
4. **Write a tool for what it does again and again, or must get right,** one AILANG file each, `NAME-recipe/tools/FILE.ail`. Every exported function is a tool.
   Its comment is the description its model reads, its type gives the arguments (one record of string, int, float, bool or lists of those), and its effects are all it may touch:

   ```ailang
   module count

   import std/fs (readFile)
   import std/list (filter, length)
   import std/string (split, trim)

   -- How many of every hundred.
   pure func percent(part: int, whole: int) -> int
   requires { part >= 0, part <= whole }
   ensures { result >= 0, result <= 100 }
   tests [((1, 4), 25), ((0, 0), 0), ((3, 3), 100)]
   { if whole == 0 then 0 else part * 100 / whole }

   pure func full(lines: [string]) -> [string]
   tests [(["a", "", "  "], ["a"])]
   { filter(\l. trim(l) != "", lines) }

   -- Count the lines in a file, and say how many of them are not empty.
   export func count_lines(a: { path: string }) -> string ! {FS} {
     let all = split(readFile(a.path), "\n")
     let some = length(full(all))
     "${show(length(all))} lines, ${show(some)} not empty (${show(percent(some, length(all)))}%)"
   }
   ```

   - Put what it works out in functions without effects, and give those `tests`. Only functions without effects can have them.
   - Say what must always hold in `requires { }` and `ensures { }`. Z3 then looks for an input that breaks it. It is good at numbers and comparisons, and weaker at text and lists.
   - **Every promise needs something that keeps it.** "Exact", "never" and "at most five" in `about` are only words to a model. Put the sum, the check or the limit in a tool, and test that very thing:
     a tool that should add needs a test that adds. What it can't read or decide, it should refuse and say so, not skip. Work with money in whole cents.
   - Use as few effects as you can. `{FS}` says more than `{Process}`, which can do anything the person can.
   - To refuse some calls of a tool it does have, export the hook `on_call(a: { arguments: string, tool: string }) -> string`: "" lets a call through, and anything else is why not.
   - Write `harness.json` first. Then saving a tool tells you at once whether it holds: its tests and contracts are tried, and the answer is in the result. There is no need to run `ailang check` or `ailang test` yourself.
   - Syntax that is easy to get wrong: `tests [...]` comes after the type and before a body in `{ }`; `&&` and `||`; no loops, so use `map`, `filter`, `foldl` or recursion; no `xs[0]`, so use `nth` or a `match`;
     `length` is in both std/list and std/string, so import one as another name: `import std/string (length as strLength)`. `ailang docs std/list` lists a module, and `ailang prompt` teaches the language.
5. **Build it** where the person wants it, with the tool `make_harness` and the recipe's folder. It writes the folder `NAME`. First it tries the tests, contracts and promises. Then an examiner, who has
   the person's words and your tools' names and arguments but not the code, writes examples, and they are run. If anything is wrong, nothing is made and it says which input did it.
   - Mend the tool so that it does what was asked for any input. The next build brings examples you haven't seen, so fitting the code to these ones doesn't help.
   - The examiner can be mistaken. If an example contradicts the person's words, or asks for something they never wanted, call `make_harness` again with an `objection` that says which and why.
   - "refused" means the tool said it couldn't, where an answer was expected. It doesn't stop the build. Mend it if the person is likely to need it, and tell them if you don't.
   - After a change to the recipe, call it again: it builds into the same folder. Don't copy files into it by hand.
6. **Try it.** Call its tool on a small file where you know the answer: `cd NAME/tools && ailang run --relax-modules --caps FS --entry count_lines --args-json '{"path": "/tmp/x.txt"}' count.ail`.
   `NAME/NAME --models` starts it without asking a model. A run with a model costs money, so leave that to the person, or ask.
7. **Say how it stands:** how to start it, what it may touch, each promise with the word `oma` gave it, what the examiner tried in plain words, what the tools refuse, and what wasn't shown or examined. `NAME/EXAMINED.md` has it all. Claim nothing that neither a tool nor `can` holds.

To change one that exists, change its recipe and build again. If the recipe is gone, the harness's own folder is one: copy its `harness.json` and `tools/` into a new folder, and change that.

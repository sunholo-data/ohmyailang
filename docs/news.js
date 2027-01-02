// What is new, for new.html. Newest first. A change that people can see adds an entry here, in the same pull request.
// date, title, what it does for you (HTML), and where they help: `run` (what to type), `demo` (a recording's name in demo/parts.js), `pr` (its number).
window.NEWS = [
  { date: '2026-12-31', title: 'See what fills the context', what: '<code>/context</code> shows what the model is sent, by part: the conversation, skills, tools, instructions and <code>oma</code>\'s own words, and about how many tokens each is.', run: '/context skills', demo: 'context', pr: 41 },
  { date: '2026-12-31', title: 'Your new harness can ask first', what: '<code>oma new-harness</code> asks whether your harness should check with you before it runs a command or changes a file outside the project.', run: 'oma new-harness', demo: 'new_harness', pr: 41 },
  { date: '2026-12-30', title: 'Answer questions in Tern by clicking', what: 'When the model gives you a choice, Tern shows the answers as buttons. Typing a number or your own words still works.', pr: 38 },
  { date: '2026-12-30', title: 'Find who calls a function', what: 'The <code>look</code> extension has a second tool, <code>callers</code>. It asks the AILANG compiler which functions call the one you name, and says in which file and line.', run: 'oma -e extensions/look.ail', pr: 37 },
  { date: '2026-12-30', title: 'What it all cost', what: '<code>oma usage</code> adds up the tokens of your saved conversations by day, month, model, conversation or folder, with about what they cost.', run: 'oma usage --by model', demo: 'usage', pr: 35 },
  { date: '2026-12-30', title: 'Your own instructions, everywhere', what: 'Put how you like to work in <code>~/.oma/AGENTS.md</code>. Each new session reads it before the project\'s <code>AGENTS.md</code>. Without it, <code>oma</code> uses the file you have for Codex or Claude Code.', pr: 34 },
  { date: '2026-12-30', title: 'Decide what it may run', what: 'With <code>--ask</code>, say yes once, or allow more: one command, a whole program, or one program in a chain, for this session, this project or always. <code>/permissions</code> lists your rules and switches asking on and off.', run: 'oma --ask', demo: 'permissions' },
  { date: '2026-12-29', title: 'Try other limits for free', what: '<code>oma replay</code> goes through a conversation you already had, and counts what other context limits would have sent. No model is asked.', run: 'oma replay --context 50000', demo: 'replay' },
  { date: '2026-12-29', title: 'It notices going in circles', what: 'If the model keeps reading what it already had, <code>oma</code> tells it so and asks for a first version.', demo: 'progress' },
];

// What is being built, in the order we expect to finish it. Take an entry out when it is in NEWS.
window.NEXT = [
  ['Tools that prove themselves', 'A tool the model writes for itself is used only if it passes its own tests and the solver finds no input that breaks its contracts. Built and tested; it waits for a release of the <code>extensions</code> package.'],
  ['Describe a harness, get a harness', 'Tell <code>oma</code> what you need. It picks the parts, writes the tools that are missing, proves them, and puts it all in one folder that runs without <code>oma</code>.'],
  ['One file that says what a harness is', 'The model, the instructions, the parts, the tools and the limits in one short file, to read, change, share and build again.'],
  ['More parts to choose from', 'Tools of its own, background jobs, MCP apps, and a harness for editors or web apps, each one line in that file.'],
];

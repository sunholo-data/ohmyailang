// The harness packages, for the map on index.html and for packages.html.
// Each: name, a line for the map, what it does, what it may touch (from the types of what it exports), what the picture shows, and
// maybe a second recording with a line about it. index.html has the same groups, in the same order. tests/test_website.py checks that.
window.GROUPS = [
  { id: 'start', title: 'Put a harness together', parts: [
    ['new_harness', 'Makes a harness of your own from these', "Asks what you want in your harness and writes it: one AILANG file, yours to change. Or it builds one from a recipe, a short <code>harness.json</code> with tools beside it, which you or a model can write. Each tool must pass its tests and keep its contracts first. What you leave out is not in the code.", 'Env, FS, IO, Process', 'Nine questions, and a working harness of 425 lines.', ['describe_harness', 'Described in words. The first tool loses the odd cents, and is refused.']],
  ] },
  { id: 'see', title: 'What you see', parts: [
    ['terminal_ui', 'Layout, Markdown and input boxes', 'Draws the screen: headings, lists, tables and code while the reply is still being written, with an input box below. What is finished goes into your terminal\'s own history.', 'IO', 'A reply in Markdown, drawn as it arrives.'],
    ['tern_surface', 'Rich content in the Tern terminal', 'Hands the drawing to the Tern terminal, which has diagrams, formulas, tables and cards of its own. The package only makes the messages, so it touches nothing.', '', 'The same agent in Tern.'],
    ['a2ui', 'Cards and forms from an agent', 'Writes and reads A2UI, a way for an agent to send a card or a form as data, which each program draws with its own parts. It gives the same card as Markdown for a terminal. The package only makes and reads the messages, so it touches nothing.', '', 'A server answers with a card, and a plain terminal shows its text.'],
    ['acp', 'Puts the agent in an editor', "Speaks the Agent Client Protocol, so an editor or another program can give the agent work, see what it does, and stop it. You say which command does a turn and what its lines mean.", 'IO, Process, Stream', 'A small client: > is what it sends, and < what the agent answers.'],
    ['agui', 'Puts the agent in a web app', "Speaks AG-UI, the protocol web apps use to show an agent at work. It reads the app's request and makes the events: text, tool calls, helpers, questions. The package only makes the messages, so it touches nothing.", '', 'One run for an app: a request goes in, and events come out.'],
    ['todo', 'A to-do list the agent keeps', 'On a long job the model lists the steps and ticks them off, so you see how far it is. The list is part of the conversation, so it comes back when you resume.', '', 'Three steps, ticked off one by one.'],
    ['questions', 'Asks the person to choose', 'When a decision is yours, the model asks and its turn ends. Nothing sits waiting: answer now with a number, or tomorrow in your own words.', '', 'The model asks where to keep the carts, and 1 is the answer.'],
    ['permissions', 'Asks before it matters', 'Decides which steps need a yes: shell commands, changes outside the project, and tools from others. Work inside the project goes on without questions. Say yes once, or allow more: all of git, say, for this session, this project or everywhere. It can use the rules you already have for Claude Code and Codex.', 'Clock, FS, Process', 'The edit needs no question. Three presses of ← turn one command into all of git, for this project. The commit then goes ahead, but the chain with rm in it asks.'],
  ] },
  { id: 'model', title: 'The model', parts: [
    ['model_choice', 'Short names for models, and their keys', 'Say <code>haiku</code> instead of <code>claude-haiku-5-5</code>, set a thinking effort, and add names of your own. A key can come from a command, such as your password manager, and is fetched only when a model needs it.', 'Env, FS, Process', 'From Claude to a model called "deep" in the middle of a chat.'],
    ['openai_responses', "OpenAI's API, streaming", "Talks to OpenAI's Responses API. Text and tool calls arrive as they are written, and the model's reasoning is kept between steps.", 'AI, Stream', ''],
    ['anthropic_messages', "Claude's API, streaming", "Talks to Claude's Messages API, with prompt caching. Claude streams in quite another way than OpenAI, and your loop gets the same reply.", 'AI, Stream', ''],
    ['gemini_messages', "Gemini's API, streaming", "Talks to Gemini's Interactions API, with a key or through Google Cloud. A third way of streaming, and the same reply again, so you can change models in mid-conversation.", 'Env, FS, Net, Stream', ''],
  ] },
  { id: 'do', title: 'What it can do', parts: [
    ['coding_tools', 'Read, write, edit, bash, grep and glob', 'The six tools of a coding agent. An edit must match the file exactly, AILANG code is checked after each save, and long output keeps its start and end.', 'FS, Process', 'Find it, fix it, write a test, run it.'],
    ['extensions', 'Tools and hooks the model writes itself', 'The model writes a tool as one AILANG file and uses it in its next step. The type says what the tool may touch, and code that touches anything else is refused by the compiler. Hooks can refuse a tool call or interrupt a reply as it streams, and tools it makes without asking can be kept to files and sites you name.', 'FS, Process', 'The first version is refused: its type didn\'t say that it reads files.'],
    ['web_pages', 'Web pages, PDFs, Office files, and search', 'Turns web pages, PDFs and Office files into Markdown on your own machine, without the menus around them. With a key for a search service it searches too.', 'Env, FS, Net, Process', 'A question answered from a PDF.'],
    ['documents', 'Reads and makes Office files, and reads PDFs and scans', 'Reads PDFs, Office files, e-books and scans as Markdown, and makes Word, PowerPoint, Excel and OpenDocument files from it. In a Word file it changes words and leaves the rest as it is. It plugs into the read, write and edit tools you have.', 'FS, Process', 'An invitation in Word: made, changed, and changed back.'],
    ['mcp_servers', 'MCP servers, local and remote', 'Gives the model the tools of MCP servers, from the same <code>mcp.json</code> other agents use. A server gets none of your keys unless you name them, and can answer with a card.', 'Clock, Env, FS, IO, Net, Process, Rand, SharedMem, Stream', 'A small weather server, and the card it sends.'],
    ['mcp_apps', 'Pages that MCP tools answer with', "Some tools answer with a small web page, such as sliders for a budget. It opens in your browser, shut off from everything but its own server. What it wants to say waits until you agree.", 'Clock, Env, FS, IO, Net, Process, Rand, Stream', 'A budget planner, one of the example apps of the MCP project, opened from <code>oma</code>.'],
    ['mcp_login', 'Signing in to MCP servers through the browser', 'Signs in to a remote MCP server through your browser and keeps the login fresh. It also works over <code>ssh</code>: paste the address your browser ended on.', 'Clock, Env, FS, IO, Net, Process, Rand', 'Signing in to a test service on this machine.'],
    ['skills', 'Instructions opened only when needed', 'A skill is a folder with instructions for one kind of job. The model sees only names and descriptions, and opens one when a job matches. The files are the same as Claude Code\'s.', 'FS', 'Two skills, and the model opens the one that fits.'],
  ] },
  { id: 'together', title: 'Several things at once', parts: [
    ['subagents', 'Helpers that work at the same time', 'The model hands parts of a job to helpers. Each has a conversation of its own, and only the answers come back, so the main conversation stays small.', 'Process, Stream', 'Three helpers, one module each.'],
    ['background_jobs', 'Long commands and helpers that report back', 'Starts a long test or a server and lets you go on talking. When it ends the model hears how, and tells you without being asked.', 'Clock, FS, Process', 'The tests run while another question is answered.'],
  ] },
  { id: 'remember', title: 'What it remembers', parts: [
    ['compaction', 'Keeps long conversations inside the limit', 'When a conversation gets too long, the model writes down what it still needs, and old tool results are left out of what is sent. Nothing is deleted: the model can ask for one back.', '', ''],
    ['sessions', 'Saves a conversation, goes on with it, or goes back', 'Saves every step as it happens, one file for each conversation. Go on with it later, or go back to an earlier message.', 'Clock, FS', 'Quit, start again, and it still knows.'],
    ['replay', 'Tries other limits on a saved conversation', 'Goes through a conversation that already happened, with the limits you name, and counts what each would have sent and what the model had to read again. No model is asked, so it costs nothing.', '', 'The same conversation as it was, and with less room.'],
    ['usage', 'What was used, and about what it cost', 'Adds up the tokens of every saved conversation, helpers included, by day, month, model, conversation or folder. It knows the prices of some models, and takes a list of your own. A model without a price gets a question mark, never a zero.', 'FS', 'Three days of work, by day and then by model.'],
    ['progress', 'Notices when the model goes round in circles', 'Counts what the model does. After 30 steps of mostly reading what it already had, without a changed file, it is told to write a first version. The package only counts, so it touches nothing.', '', 'It reads the same file again and again, is told so, and writes.'],
    ['undo', 'Takes back file changes, and redoes them', 'Takes back the files changed for your last message, and brings them back if you ask. It needs no git. What shell commands changed is not covered.', 'FS', 'One file put back and one removed, and then both again.'],
    ['context', 'What the model is sent, by part', 'Shows what fills the context: the conversation, each skill, each tool, each instructions file and the harness\'s own words. The total is what the model\'s provider counted; the parts are estimates.', '', 'After one question, by part and then skill by skill.'],
  ] },
];

// What you don't see at work: for building and testing harnesses.
window.ALSO = [
  ['harness_starter', 'The harness that new ones are made from'],
  ['harness_test', 'Tests that write files and start programs, and a scripted model to test a harness with'],
  ['worker_rpc', 'Messages to and from a program that keeps running, one per line'],
];

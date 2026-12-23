# Forks: plan

## Get the words right

The request is worded so that it brings the wrong work. When your own reply missed the user: [The reply didn't land](forks-words.md#the-reply-didnt-land). When the words are fine and the goal is open, the next table.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: give your reading in one line and start | Shows how you took it | The request has one sensible reading | Free. A quiet misreading slips past |
| No skill: name the term yourself | Answers "what is this called?" | One thing, one field, and you are sure of the word | One line. No source, and no neighbouring terms |
| `in-your-own-words` | States goal, obstacle and success check, with your assumptions | The user asks to hear it back, or two readings are possible | Shows a wrong assumption early. It doesn't wait for a yes, so ask when the wrong reading would do harm |
| `reframe` | Teaches up to twelve expert terms, each with a real use, then rewrites the description | The user has no word for it, or searches and plans keep missing what they mean | Later prompts land in the right field. Slow, because it opens every link |

## Aim an unclear brief

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `sharpen` | Rewrites the brief with user, visible change, check and limits | The job is clear and the brief is short | At most one question |
| The `oh-my-claudecode:analyst` agent | Turns a decided scope into testable criteria and lists what nobody asked | The user knows what they want, and the edge cases are missing | Finds gaps without an interview. One pass; it decides nothing |
| `omc-plan` ⛔ | Asks one question at a time, has the analyst look for gaps, then writes the plan | The goal is known, and only a few choices about scope are open | Interview and plan in one leg. It asks less deeply, and the plan waits for a yes |
| `deep-interview` ⛔; `--frontier` asks a round at a time | Asks until little is left open, then writes a spec | The user hasn't decided yet | The user's decisions, not your guesses. Their time |
| `sdd` ⛔ | A shorter interview; spec and plan stay in the repo, and tests come first | The team wants to keep and review the spec | A spec next to the code. A stop at each step, and no other skill reads it |
| `ask-navigator` ⌨ | Charts the open decisions as issues and settles one per session | The goal won't fit in a sentence, or the first three open decisions can't be named | Works on fog that an interview can't. Several sessions, the user's signature twice, and an issue tracker |

## Take in a request from someone else

A support agent's chat log, a customer's complaint, a colleague's wish.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `debug --playbook bug-fix` | Takes the message as a bug report and starts by reproducing it | It describes a fault that you can reproduce | No paperwork. Wrong if the real request is a change of behaviour |
| `sharpen` | Turns the message into a brief with user, check and limits | It is a wish, and the person who gave it to you may decide | At most one question. Nobody else has agreed to it |
| `deep-interview` ⛔ | Asks the person until a spec stands | The one who wants it also decides, and is at the keyboard | Their decisions, first-hand. Their time; useless with only a pasted log |
| `intent` ⌨ | Batched questions fill a five-section document; a supervisor submits it, the product owner signs | The one who reports isn't the one who decides, and the team wants a record | A signed brief that `launch` ⌨ accepts. Two more people, a tracker, Chinese section headings |
| `harbor` ⌨ | Checks each claim, then gives the maintainer one question per open decision | It came in as an issue or PR on the tracker | Handles a queue and reuses earlier decisions. Every new judgement waits for a signature |

## Understand code that you don't know

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: read it | You open the files | You know which one or two files matter | Free. The files stay in your context |
| The `oh-my-claudecode:explore` agent | A small model searches from several angles and returns absolute paths | The question is "where?" | Cheap, and the search stays out of your context. Places, not a mental model |
| `how` | One read-only `oh-my-claudecode:architect` agent walks the main path, with `file:line` for each claim | The default: one part, before you change it | Facts to design on. No critique and no reasons; without permission to use agents it stops |
| `teach` | Runs `how` and `why` as needed, then gives the smallest full explanation, with pictures | A person wants to learn it | Pitched at the learner, deeper on request. Both searches; too much for your own preparation |
| `research --playbook investigation` | Traces the part, then adds gotchas, a recommendation and a table of tradeoffs | The answer has to end in a choice | Disagrees with a wrong premise. It writes no design and no code |
| `pathfinder` ⌨ | Draws a flowchart per feature and lists duplicated concerns, in `.omc/pathfinder/` | Whole features seem to do the same thing, before a merge of them | A script checks its citations. An agent per feature, and the user approves the boundaries first |
| `learn-codebase` ⌨ | Reads every text file in full, page by page | A small repo and a whole session of work in it | Misses nothing, and resumes after a compaction. It gives a token estimate and doesn't stop at it: ask the user when that is large |

## Find out why the code is like this

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: `git blame` on the line, then its commit | One look at the change that brought it in | One line, and the commit message explains itself | A minute. The first commit can be out of date: a later one may have changed the reason |
| `why` | Reads commits, PRs, issues and incident records by authority; marks evidence, inference and guess | Something odd gets removed, or work rests on "we did that because" | Quotes people's decisions word for word and says "no record found". Only as good as the history |
| `trace` | Rival explanations compete on evidence | You ask why it behaves so, not why somebody chose it | Finds a cause that no record holds. Three agents: see [Find a cause](forks-prove.md#find-a-cause) |
| No skill: ask the author ⛔ | One question, with what `why` found | `why` found no record, and a wrong guess would cost | The only source left. A wait; their answer belongs in the commit or a decision record |

## Get a fact that isn't in the repo

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: fetch the official page | One page, read by you | You know which page holds it | Seconds. One source, and perhaps the wrong version |
| The `oh-my-claudecode:document-specialist` agent | Searches local docs, then curated and official ones; returns links and versions | One question about a library, API or paper, and the page is unknown | Its reading stays out of your context. One agent, one view |
| `research` | Repo first, then official docs; keeps what was verified apart from what was inferred | The default when a plan rests on the answer, or sources may contradict each other | Reports the contradiction, with version and date. Slower, and it keeps going until nothing new turns up |
| `external-context` | Splits the topic into two to five parts, one search agent for each | The user asked for a wide search: a comparison of libraries, common practice | Breadth in the time of one search. Up to five agents, and no step weighs their claims |
| `architect --playbook prototype` | Tries it in a scratch folder | The docs are silent, or don't match what you see | True for your version and machine. A throwaway; it needs the thing installed already |

## Answer from a data file

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: read it, or a jq or awk line | You look, or count | It fits on a screen, or one count answers it | Free. Quoted commas and odd types break one-liners |
| The `oh-my-claudecode:scientist` agent | Statistics in plain Python, with limitations stated | The numbers are already in the conversation | Findings tied to a computed figure. It can't open a file, import a library or draw a chart |
| `data-analysis` ⌨ | DuckDB or Polars filters and sums inside the file; reports query, rows and time | A large file, a join or grouping, and the user is here to type it | Repeatable, and only the result is loaded. Both packages, installed after a yes; no Excel |
| No skill: your own DuckDB query or script | The same work without its report | The same, and nobody is here to type the command | Keeps an unattended run going. State query, input and row count yourself; stop if a package is missing |

## Settle the shape, before there is code

`architect` draws, a critic doubts, `ralplan` has both argue over one plan until they agree. `arena`, `loft` and a prototype decide by trying.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `execute` | Builds at once | One shape is obvious and fits what is there | Free. A wrong shape shows up only in the review |
| `architect` | Sketches two shapes, picks one, records why the other lost | A signature, data shape or module is new or shared | A bad shape dies before it has code. One pass, and nobody else checks the pick |
| `architect` → the `oh-my-claudecode:critic` agent, given the path of the design as Markdown | Adds one hostile reader who looks for what is missing | The same, and a wrong pick would cost a rework, but can be undone | A second opinion without an approval stop or a loop. One more pass; its findings go back to `architect` once |
| `omc-plan --direct` ⛔; without the flag it interviews on a broad request | Writes ordered steps with testable criteria | The shape is clear and the order of the work isn't | A plan that others can build from. An approval, and nobody has doubted it |
| `omc-plan --review`; it reads `.omc/plans/`, so save a pasted plan there first | The critic approves a finished plan, sends it back or rejects it | A plan exists and you want its gaps | One pass. It draws nothing new |
| `ralplan` ⛔; `--deliberate` when it is hard to undo; `--interactive` shows the user a draft, and approving its plan starts the build | Planner, then architect and critic apart on the same plan, until both agree | Several components, or hard to undo: a data migration, deletion, auth, money | The strongest check on paper, with a decision record, and the only plan that `autopilot` builds without planning again. Up to five rounds of three agents, then an approval |
| `architect` → `ralplan` ⛔, the design in its brief | The panel judges a shape that is already drawn | The shape is open and the work is hard to undo | Both prices. For anything less, the panel compares options itself |
| `architect --playbook prototype` | Tries the alternatives in a scratch folder and measures | Logic, timing or behaviour decides, and no taste is involved | Evidence instead of argument. A throwaway |
| `loft` ⛔ | Three layouts, or one clickable model, for the user to react to | Only the user's eye can decide | The user's own answer, before the real screen exists. Their time; it pushes a `loft/` branch, so ask for that too |
| `architect` ⛔, with the user's yes to `arena` "for the design only" in its brief | Several agents each draw a design for one brief; the best is picked and improved | `architect` ended with two shapes that paper can't separate, and the wrong one locks you in | Designs that didn't influence each other. One design per candidate, no code |
| `arena` ⛔ | The same with the whole work, one worktree each | The user wants several built and compared, or only running code can tell them apart | Proof by building. The work once per candidate. With Claude agents alone nobody but you judges, because it takes a judge only from another vendor |

## Make a repo ready for agents

The rows add up: the chain is in [routes.md](routes.md#understand-write-publish-tend). With only one to spend, take the first whose fact holds.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `execute` with `agent-doc-discipline` | Writes one file or rule that a fresh session can act on | You know what is missing | Smallest change. It finds no other gaps |
| Claude Code's `/init` | Reads the repo and writes one root `CLAUDE.md` | No agent file yet, and one person's repo | One pass. No glossary, no upkeep |
| `drydock` ⛔ | Starts or extends `CLAUDE.md` and `GLOSSARY.md`; every other folder waits for its first use | Several people and agents will build here, or `launch` ⌨ comes next | Shared terms, and it overwrites nothing. Questions about language, stack and tracker; not for a throwaway |
| `drydock --check` | Lists dead paths, unused terms and missing files, read-only | It was set up before and may have drifted | A report, and no edit. Knows only its own layout |
| `ai-slop-cleaner <files> --agent-docs`; `--review` only reports | Tests each claim: a check replaces what can be enforced, the rest shrinks | The files exist, and are long or repeat the code | Less to load in every session. Proving the surviving prose takes repeated runs and a yes |
| `create-verification-skill` | Writes and tries steps that start, drive and clean up the app | Agents find the code but can't prove a change in the app | Proof instead of "tests pass". Needs a base that builds; one journey is proven, the rest marked open |
| `deepinit` | Writes an `AGENTS.md` in every folder, parents first | A large repo whose folders have their own rules | Notes arrive when a folder is opened, but only through OMC's hook. Many agents, and file lists that age; only `## Manual Notes` survives a rerun |

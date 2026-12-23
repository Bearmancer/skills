# Forks: words

## The reply didn't land

Ask what went wrong: the wording, the idea, the words for the idea, or the length. If you can't tell, `bro` first, because it costs one message.

| How                        | What it does                                                            | When                                                          | Why, and the price                                                                                          |
| -------------------------- | ----------------------------------------------------------------------- | ------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `bro`                      | Says the last message again without jargon, every fact and number kept  | The default: right content, too dense                         | One message, and it owns up to anything overstated. It adds no explanation, so a missing idea stays missing |
| `minimal-prose-discipline` | Tests each line of a reply: substance, or something to act on           | The replies are too long or full of narration, not unclear    | Applies while you write. It isn't a mode, so a lasting wish goes through `remember`                         |
| `diagram`                  | Replaces the paragraph with the smallest picture that carries it        | The reader has to hold a structure or an order in their head  | Seen at a glance. No help with an unfamiliar term                                                           |
| `teach`                    | Digs with `how` and `why`, then gives the smallest complete explanation | The user lacks the idea itself, or asks why it has that shape | Mechanism and reason, fitted to what they know. An investigation; it changes no file                        |

## Write for people or for agents

One agent that has to act on the text makes it a text for agents, even if people read it too.

| How                                                                     | What it does                                                                 | When                                                                   | Why, and the price                                                                                    |
| ----------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `minimal-prose-discipline`                                              | Cuts filler and narration, keeps commands, errors and numbers exact          | A chat reply or a report on work in progress                           | Loaded, not run: no agent, no file. It leaves documents, tickets and commit messages alone            |
| `technical-writing`                                                     | Picks one kind of document, puts the outcome first, gives each fact one home | A new text for people: README, RFC, PR body, commit message            | One standard over all of them. You draft and check it yourself                                        |
| `technical-writing <file> --unslop`                                     | Edits by numbered rules, with a local phrase checker                         | The text exists, is right, and sounds machine-made                     | Meaning and tone stay. The checker sees only a few phrases, so a separate reader compares             |
| The `oh-my-claudecode:writer` agent, told to follow `technical-writing` | A small model drafts, and runs each example and command                      | A long README or API reference with known facts                        | Your context stays free. A small model, so not for argument or judgement                              |
| `agent-doc-discipline`                                                  | Makes each rule checkable, with its reason, and each step end in a test      | `CLAUDE.md`, a spec, a ticket or a skill gets written or changed       | A fresh session can act on it alone. Too strict for a story or a README                               |
| `ai-slop-cleaner --agent-docs`                                          | Audits existing agent files claim by claim                                   | Those files have grown, and some rules are already enforced by a check | Removes only what a real check replaces. Slower: each removal needs a check that fails on a violation |

## Words or a picture

| How                                | What it does                                               | When                                                                    | Why, and the price                                                                     |
| ---------------------------------- | ---------------------------------------------------------- | ----------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| No skill: a sentence               | Says it                                                    | One sentence answers it honestly                                        | The body of `diagram` sends you here itself                                            |
| No skill: a table                  | Lines up the same facts for each option                    | The reader compares, and nothing flows or nests                         | Easy to look up. It shows no order and no ownership                                    |
| `diagram`                          | Picks one text view: pseudocode, a tree, a diff or Mermaid | Control flow, nesting, ownership or the shape of a change               | Stays in the conversation. One view, two at most; Mermaid needs a client that draws it |
| `diagram`, asked for its HTML page | Writes one page in the product's own style and opens it    | A screen layout, a before and after, or too dense for Mermaid           | Real labels and layout. A file, and more work than a text view                         |
| `teach`                            | Builds a series of pictures, one new part at a time        | Three or more moving parts, and the reader is new to them               | The reader never meets the whole at once. It investigates first                        |
| `loft` ⛔                          | Three layouts or a clickable model to react to             | The picture is of a screen that doesn't exist, and the user must choose | A decision, not an explanation. It pushes a branch                                     |

## Hand it over as a file

| How                                                              | What it does                                           | When                                                                          | Why, and the price                                                                                                                                  |
| ---------------------------------------------------------------- | ------------------------------------------------------ | ----------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| No skill: the `.md` file                                         | Leaves the source as it is                             | The reader works in the repo or on GitHub                                     | Nothing to install, nothing to keep in step. Raw text elsewhere                                                                                     |
| `omc docs export <file.md> --to docx`, `--to pptx` or `--to pdf` | Converts with a local pandoc                           | The user has approved the text and asked for the file                         | For docx and pptx, `--reference-doc` takes a company style. An existing file needs `--force`. No check of the text; PDF also needs typst or xelatex |
| `doc-delivery <file.md> docx` ⌨, or pptx or pdf                  | Shows the text, waits for a yes, then runs that export | Nobody has approved the text, or it isn't written yet and its agent drafts it | A stop before the file goes out. It never installs a missing converter, only prints the line                                                        |
| `diagram`, asked for its HTML page                               | One page, styled like the product                      | The layout carries the message, and a browser is enough                       | No converter. Hard for the reader to edit                                                                                                           |

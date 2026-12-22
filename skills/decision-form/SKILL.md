---
name: decision-form
description: "Decision page with tick boxes, saved to a secret gist: many open choices at once, or a questionnaire to answer from a phone, when the question tool will not do. Needs the PC. Not for forms inside an app."
---

# Decision form

A page of open choices that the user answers by clicking, served from the PC to the user's own devices. Each question on it is a **real decision**: one that only the user can make.

`<skill dir>` is the folder that holds this file.

## Steps

1. **Settle what to ask.** Finding facts is your job: look them up, and keep only what the user has to choose. For each claim that a question rests on, run or read something that proves it; where there is no proof, its `explain` says so. When an earlier note from the user asked something, answer that first. Done when every question is a real decision and every claim is proven or marked.
2. **Write `questions.json`** as [below](#questions), in a form folder that lasts: inside the project or EPIC folder, never a temp folder.
3. **Read Fibery into `fibery.json`** in the same folder, as [below](#fibery). Read it live in every round: an old file or a row typed from memory shows the user a state that is gone.
4. **Serve** the form:

   ```powershell
   & "<skill dir>/scripts/host.ps1" up -Form "<folder>"
   ```

   It names each fault in the two files, and you fix the file. Otherwise it prints the form link and the gist link: give the user both, then stop and wait. After any edit to either file, run it again.
5. **Read the answers** when the user says they are done:

   ```powershell
   uv run "<skill dir>/scripts/form.py" read "<folder>"
   ```

   It prints the ticks, the notes and the ids still open, and saves `answers.json`. Take them as [below](#answers). Done when every question has an answer you can act on, or is in the next round: a new folder that holds only the open items.
6. **Close** with `host.ps1 down`. The gist stays.

## Questions

```json
{
	"title": "Search tool decisions",
	"questions": [
		{
			"id": "tavily-command",
			"group": "Search tools",
			"title": "Tavily typed command",
			"text": "Should the skill keep the typed command?",
			"explain": "Tavily is a web search company. The skill can call it in two ways: through MCP, a tool the agent calls itself, or with the typed command `tvly search`. Today the skill lists both. For example, when the MCP call fails, the agent types `tvly search`.",
			"options": [
				{
					"label": "Keep typed command",
					"explain": "`tvly search` stays listed as the second way.",
					"rec": true
				},
				{
					"label": "Remove typed command",
					"explain": "Only MCP stays. When MCP fails, the agent has no Tavily search."
				}
			]
		}
	]
}
```

- **`group`**, optional, places the question: in a project's tab when it equals the name of that Fibery project, otherwise in the Overview tab under that heading.
- **`rec`**, optional, prints "recommended" beside the box. Every box starts unticked: the ticks are the user's alone.
- The page adds a note field to each question, and one called "Anything else" at the end.
- Questions, boxes and ticks have no limit. Ask everything in full, however long the form gets.

### One box, one thing

Each box holds one thing, and the user ticks each one that they want. `up` refuses a label whose words join several, but it sees only words. Check the meaning yourself: "Vendor backups" and "Safety checks" each hide a group, and "Keep all" or "Remove all" hides every one. Give each member its own box.

### Explain from zero

Write each question and each box for a reader with no context and no file open.

- Define each term where it first appears, in plain words. A codename or metaphor fails: the user could not tell what "two witnesses" meant.
- Name the real tool, file or page, where "the tool", "the tag" or "the table" alone would leave them guessing.
- Give one concrete example.
- A question's `explain` says what the thing is, what happens today and why you are asking. A box's `explain` says what ticking it does and what is lost, for that box only.
- Put the facts themselves in the text, in place of a reference to a card, a decision record or a document.

## Fibery

The page always shows the user's Fibery as tabs: Overview, one per project with its tree of issues and sub-issues, Labels and Documents. `fibery.json` has six keys:

- **`workspace`**: the workspace's name.
- **`read`**: when you read it, with the time zone.
- **`projects`**, **`issues`**, **`labels`** and **`documents`**: the rows that the Fibery MCP's `query` returns for these, kept as they come, `url` included. Each result must say `"hasNext": false`.

```json
{
	"projects": { "q/from": "Dev/Project", "q/select": { "name": "Dev/Name" }, "q/limit": "q/no-limit" },
	"issues": {
		"q/from": "Dev/Issue",
		"q/select": {
			"id": "fibery/public-id",
			"title": "Dev/Name",
			"project": ["Dev/Project", "Dev/Name"],
			"parent": ["Dev/Parent Issue", "fibery/public-id"],
			"status": ["workflow/state", "enum/name"],
			"labels": { "q/from": "Dev/Labels", "q/select": { "name": "enum/name" }, "q/limit": 50 }
		},
		"q/where": ["=", ["workflow/state", "workflow/Final"], false],
		"q/limit": "q/no-limit"
	},
	"labels": { "q/from": "Dev/Labels_Dev/Issue", "q/select": { "name": "enum/name" }, "q/limit": "q/no-limit" },
	"documents": {
		"q/from": "Dev/Document",
		"q/select": {
			"title": "Dev/Name",
			"projects": { "q/from": "Dev/Projects", "q/select": { "name": "Dev/Name" }, "q/limit": 50 }
		},
		"q/limit": "q/no-limit"
	}
}
```

The `issues` query returns every open issue. Leave out its `q/where` to show the closed ones too. The page also groups issues by an `initiative` and labels by a `group`, both text, when rows have them.

## Serving

- `up` needs PowerShell 7, uv, a logged-in `gh` and Tailscale on the PC. The form link opens only on devices in the user's tailnet.
- **A secret gist is unlisted, not private**: anyone with its link can read it. It holds the answers and the form's title, and an answer repeats the labels that were ticked, so keep keys, passwords and personal data out of the questions. The page, `fibery.json` included, stays on the tailnet.
- **One port per form.** `-Port` on `up` and `down` defaults to 8765. `up` on a port that serves another form replaces that form.
- `up` makes the gist once and records it in `gist-id.txt`, which works only in the folder it was made for.
- The server is the scheduled task `decision-form-<port>`. After a sign-out or a restart of the PC the form link is dead until you run `up` again. The answers and drafts are kept.
- From the PC, probe `http://127.0.0.1:<port>/`. By the name `localhost` the server answers 404.

Before you try out a form, or change the page or a script, read [`references/testing.md`](references/testing.md). **Only the user presses Submit on their form**: a press of yours saves answers that they never gave.

## Answers

- A question with no tick and no note is unanswered, whatever was recommended.
- A note beats a tick.
- A note without a tick is an answer or a question. Read it literally.
- "Huh" or "what is X" means that the explanation failed. Explain it from zero and ask again.
- When a note says to find something out, find it, report it, then ask what remains.
- When ticks conflict with each other or with a note, ask which one holds.
- Rewording a question, or any of its boxes, drops its saved answer and its draft: the user answers it afresh.
- Each Submit replaces all the saved answers, and drops drafts begun before it on other devices. The gist's revisions keep the earlier answers, for when an old page left open elsewhere overwrote them.

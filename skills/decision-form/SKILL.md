---
name: decision-form
description: "Decision page with tick boxes, saved to a secret gist: many open choices at once, or a questionnaire to answer from a phone, when the question tool will not do. Needs the PC. Not for forms inside an app."
---

# Decision form

The user answers by clicking. Ask them only for real decisions.

## 1. Before asking

- Finding facts is your job. Look them up, and ask only what the user has to choose.
- For each claim a question rests on, run or read something that proves it. When there is no proof, say so in `explain`.
- When an earlier note from the user asked something, answer it before you ask anything new.

## 2. Read Fibery into `fibery.json`

The page always shows the Fibery taxonomy as tabs: Overview, one tab per project, Labels and Documents. A project's tab shows its tree of initiatives, issues and sub-issues, followed by that project's questions.

In every round, read live Fibery with the Fibery MCP (query `Dev/Project`, `Dev/Issue`, `Dev/Labels` and `Dev/Document`, and page with `q/limit` and `q/offset`), then write `fibery.json` into the form folder. Never reuse an old file, and never type rows from memory.

```json
{
	"workspace": "lord-lance",
	"read": "2026-12-03 21:40 IST",
	"projects": [{ "name": "RCO 125", "url": "https://lord-lance.fibery.io/Dev#/Dev/database/Dev/Project/..." }],
	"issues": [
		{
			"id": "42",
			"title": "Self-sufficiency plan",
			"url": "https://lord-lance.fibery.io/Dev#/Dev/database/Dev/Issue/...",
			"project": "RCO 125",
			"initiative": "Music",
			"parent": null,
			"status": "To Do",
			"labels": ["Workstream"]
		}
	],
	"labels": [{ "group": "Type", "name": "Workstream" }],
	"documents": [
		{
			"title": "Failure reference",
			"url": "https://lord-lance.fibery.io/Dev#/Dev/database/Dev/Document/...",
			"project": null
		}
	]
}
```

- `status` is the Fibery workflow state as read live (for example `To Do`, `In Progress` or `Done`).
- Include every open issue. The script refuses an issue whose project is not listed.
- `project`, `initiative`, `parent` and a label's `group` are `null` when there is none.
- The page serves this file on the tailnet. The gist holds only the answers.

## 3. Write `questions.json`

Put it in a form folder that lasts, inside the project or EPIC folder, never in a temp folder.

```json
{
	"title": "Search tool decisions",
	"questions": [
		{
			"id": "tavily-command",
			"group": "skills",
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

`group` and `rec` are optional. Everything else is required.

When `group` equals the name of a Fibery project, the question sits in that project's tab. With any other `group`, or none, it sits in the Overview tab.

There is no limit on questions, boxes per question or ticks. Never trim or merge them to make the form shorter.

### One box, one thing (mandatory)

- Each box holds one thing, never a list, a group or a combination.
- A `label` must not contain `,`, `;`, `/` or the word "and". The script refuses the form if one does.
- The script sees only words, so check the meaning yourself: "Vendor backups" and "Safety checks" each hide a group. Give every member its own box.
- Never offer "Keep all" or "Remove all". The user ticks each item.

### Explain from zero (every question and every box)

- Write for a reader who has no context and no files open.
- Define each term where it first appears, with no metaphors and no codenames. "Two witnesses" failed because the user could not tell what a witness was.
- Name the real tool, file or page. "The tool", "the tag" or "the table" alone is not enough.
- Give one concrete example.
- A question's `explain` says what the thing is, what happens today and why you are asking.
- A box's `explain` says what ticking it does and what is lost, for that box only.
- Leave out references to cards, decision records and documents.

Never tick a box in advance. `rec` only prints "recommended". The page adds a note field to every question, plus one called "Anything else".

## 4. Serve

```powershell
& <skill dir>/scripts/host.ps1 up -Form <folder>
```

`up` refuses a bad form, creates the secret gist once (`gist-id.txt`, bound to that folder, so a copy is refused), runs the server as the scheduled task `decision-form-<port>`, runs `tailscale serve`, and prints the form link and the gist link.

- After you edit `questions.json` or `fibery.json`, run `up` again.
- `-Port` defaults to 8765. Each form needs its own port.
- It needs pwsh 7, uv, a logged-in `gh`, and tailscale.
- A secret gist is unlisted, not private: anyone with the link can read it. Keep keys, passwords and personal data out of the questions.
- The form link works only on devices in the user's tailnet.
- Probe the server at `http://127.0.0.1:<port>/`, not `localhost`. `form.py` accepts only the Host `127.0.0.1:<port>` and the tailnet name, so `localhost` returns 404.
- `assets/form.html` fetches `form.json` and `submit` by relative URL. Change it together with the `Handler` routes in `scripts/form.py` (`/`, `/form.json`, `/submit`) and its Host and Origin checks, because otherwise the page and the server break each other.

Give the user both links, then stop and wait.

## 5. Test

Never press Submit on the user's form, because that writes answers the user never gave.

To test, make a copy: put only `questions.json` and `fibery.json` in a temp folder (never `gist-id.txt`, which is refused there). Run `up -Form <temp> -Port 8766`, click through it, press Submit, run `read`, then `down -Port 8766`, and delete that temporary gist with `gh gist delete <id> --yes`.

A test page that opens a confirm dialog (the clear-all button) blocks script evaluation until the dialog is answered. Answer it with the browser tool's dialog handler, and never ignore it.

When a question is reworded, its old answer is dropped and its boxes start unticked. A browser draft older than the saved answers is dropped too. A draft saved with no `sigs` key is migrated on load and never dropped, because the old loader silently lost unsent drafts. After any change to the draft storage format, probe a draft of each shape (with `sigs`, without it, and with a stale base) before you ship.

## 6. Read answers

```powershell
uv run <skill dir>/scripts/form.py read <folder>
```

This saves `answers.json` and prints the ticks, the notes and the ids that are still open.

- A question with no tick and no note is unanswered. Never apply the recommendation in its place.
- A note beats a tick.
- A note without a tick is an answer or a question. Read it literally.
- "Huh" or "what is X" means the explanation failed. Explain it from zero and ask again. Never guess.
- When a note says to find something out, find it, report it, and then ask what remains.
- When ticks conflict with each other or with a note, ask. Never pick one yourself.
- For the next round, use a new folder that holds only the open items.

## 7. Close

```powershell
& <skill dir>/scripts/host.ps1 down -Port <port>
```

The gist stays.

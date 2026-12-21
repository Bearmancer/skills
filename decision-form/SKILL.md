---
name: decision-form
description: "Build a clickable tick-box decision page saved to a secret gist when the question tool will not do."
---

# Decision form

User clicks. Agent asks only real decisions.

## Voice

Write form text and chat in short, plain, complete sentences. Copy numbers, error strings and limiting words (not, never, only, except) exactly.

## 1. Before asking

- Facts: agent's job. Look up. Ask only what user must choose.
- Run or read proof for each claim a question rests on. No proof: say so in `explain`.
- Earlier note asked something: answer it first.

## 2. Read Fibery into `fibery.json`

Page always draws Fibery taxonomy as tabs: Overview, one tab per project, Labels, Documents. Project tab: tree of initiative, issue, sub-issue, then that project's questions.

Every round: agent reads live Fibery with the Fibery MCP (query `Dev/Project`, `Dev/Issue`, `Dev/Labels`, `Dev/Document`; page with `q/limit`/`q/offset`), writes `fibery.json` into form folder. Never reuse old file. Never type rows from memory.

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

- `status`: Fibery workflow state as read live (e.g. `To Do`, `In Progress`, `Done`).
- Every open issue. Script refuses issue whose project is not listed.
- `project`, `initiative`, `parent`, label `group`: `null` when none.
- Page serves file on tailnet. Gist holds answers only.

## 3. Write `questions.json`

Put in durable form folder (project or EPIC folder, never temp).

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

Optional: `group`, `rec`. Rest required.

`group` equal to Fibery project name: question sits in that project's tab. Any other `group`, or none: Overview tab.

No limit: questions, boxes per question, ticks. Never trim or merge to shorten.

### Granular, mandatory

- One box, one thing. No list, group or combo inside a box.
- Banned in `label`: `,` `;` `/` and the word "and". Script refuses form.
- Script sees words only. Agent checks meaning: "Vendor backups", "Safety checks" hide groups. One box per member.
- Never "Keep all" or "Remove all". User ticks each.

### Remedial `explain`, every question and every box

- Reader: zero context, no files open.
- Define each term at first use. No metaphor, no codename. "Two witnesses" failed: user could not tell what a witness was.
- Name real tool, file or page. Bare "the tool", "the tag", "the table" fails.
- Give one concrete example.
- Question `explain`: what thing is, what happens today, why asking.
- Box `explain`: what ticking does, what is lost. That box only.
- No card, decision-record or document references.

Never pre-tick. `rec` only prints "recommended". Page adds note field per question plus "Anything else".

## 4. Serve

```powershell
& <skill dir>/scripts/host.ps1 up -Form <folder>
```

`up` refuses a bad form, creates secret gist once (`gist-id.txt`, bound to that folder: a copy is refused), runs server as scheduled task `decision-form-<port>`, runs `tailscale serve`, prints form link and gist link.

- Edited `questions.json` or `fibery.json`: run `up` again.
- `-Port` default 8765. One form per port.
- Needs pwsh 7, uv, `gh` logged in, tailscale.
- Secret gist is unlisted, not private: anyone with link can read it. Keep keys, passwords and personal data out of questions.
- Form link works only on user's tailnet devices.
- Probe the server at `http://127.0.0.1:<port>/`, not `localhost`. `form.py` accepts only Host `127.0.0.1:<port>` and the tailnet name, so `localhost` returns 404.
- `assets/form.html` fetches `form.json` and `submit` by relative URL. The `Handler` routes in `scripts/form.py` (`/`, `/form.json`, `/submit`) and its Host and Origin checks change together: the page and the server break each other otherwise.

Give user both links. Stop. Wait.

## 5. Test

Never press Submit on user's form: it writes answers user never gave.

Test copy: put only `questions.json` plus `fibery.json` in temp folder (never copy `gist-id.txt`: refused), `up -Form <temp> -Port 8766`, click, Submit, `read`, `down -Port 8766`, delete that temp gist with `gh gist delete <id> --yes`.

A test page that opens a confirm dialog (the clear-all button) blocks script evaluation until it is answered: handle the dialog with the browser tool's dialog handler, never ignore it.

Reworded question: its old answer is dropped, box starts unticked. Browser draft older than saved answers is dropped. A draft saved with no `sigs` key is migrated on load, never dropped: the old loader silently lost unsent drafts. After any change to the draft storage format, probe a draft of each shape (with `sigs`, without, stale base) before shipping.

## 6. Read answers

```powershell
uv run <skill dir>/scripts/form.py read <folder>
```

Saves `answers.json`. Prints ticks, notes, open ids.

- No tick and no note: unanswered. Never apply recommendation.
- Note beats tick.
- Note without tick: answer or question. Read literally.
- "Huh", "what is X": explanation failed. Explain from zero, ask again. Never guess.
- Note says find something out: find it, report it, then ask what remains.
- Ticks conflict, or tick conflicts with note: ask. Never pick.
- Next round: new folder, only open items.

## 7. Close

```powershell
& <skill dir>/scripts/host.ps1 down -Port <port>
```

Gist stays.

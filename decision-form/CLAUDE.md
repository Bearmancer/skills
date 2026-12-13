# decision-form

**Parent context:** `../CLAUDE.md`

## Purpose

Builds a clickable tick-box page from `questions.json` and `fibery.json`, serves it on the tailnet, and saves answers to a secret gist, through a Python server and a PowerShell host script.

## Key Files

| File       | Description                                                                                      |
| ---------- | ------------------------------------------------------------------------------------------------ |
| `SKILL.md` | Skill entry point: writing questions, reading Fibery, serving, testing, reading answers, closing |

## Subdirectories

| Directory  | Purpose                                                                                                                                                                                                                                       |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `assets/` | `form.html`, the form page (see `assets/CLAUDE.md`) |
| `scripts/` | `form.py` server and `host.ps1` wrapper (see `scripts/CLAUDE.md`) |

## For AI Agents

- `form.py` is the validator. Its `BUNDLED` pattern (`,` `;` `/` and the word "and") and its `SHAPE` table of required `fibery.json` keys must match `SKILL.md`; change both together.
- `sigs()` hashes a question's title, text, explain and every option's label and explain. Editing any drops that question's saved answer by design; changing the hashed fields changes that rule.
- A draft saved in the old storage shape (no `sigs` key) is migrated on load, never dropped: the loader that restores only drafts carrying a base version silently lost unsent drafts. After any change to the draft storage format, probe a draft of each shape.
- `gist-id.txt` records the folder it was made for, and `gist_id()` refuses a copy in another folder or in a temp folder. Keep that: it stops a test form writing to the real gist.
- `form.html` fetches `form.json` and `submit` by relative URL. The `Handler` routes in `form.py` (`/`, `/form.json`, `/submit`) and its Host and Origin checks must stay in step.
- `host.ps1` stops a process holding the port only when its command line matches `*decision-form*form.py*`. Keep `form.py` under a folder named `decision-form`, or `up` refuses the port.
- `host.ps1` names the scheduled task `decision-form-<port>`; `SKILL.md` and the test steps refer to it by that name.
- Never declare top-level `top`, `name`, `status`, `parent` or `length` in `form.html`'s classic script: `const top` collides with `window.top`, the script fails to parse and the page stays on `Loading...`. Read the console first.
- A test leaves the host as it found it: `down -Port <port>` removes task `decision-form-<port>`, the temp form folder and the test gist.

## Dependencies

- `uv`, which runs `form.py` (standard library only).
- `gh`, called by `form.py` for the gist API.
- `tailscale`, called by `form.py` and `host.ps1`.
- PowerShell 7 with the `ScheduledTasks` and `NetTCPIP` cmdlets, used by `host.ps1`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.

# Try a form, or change the page

## Try a form

Use a copy, with a gist of its own:

1. Put `questions.json` and `fibery.json` alone in a new temp folder. `up` refuses the `gist-id.txt` of another folder, which is what keeps a test out of the user's answers.
2. Run `up -Form <temp folder> -Port 8766`, or another free port, and click through the page. Press Submit, then run `read` on that folder.
3. Leave the PC as you found it: run `down -Port 8766`, delete the test's gist with `gh gist delete <id> --yes`, with the id from the temp folder's `gist-id.txt`, then delete the temp folder.

If a page opens a dialog, script evaluation in the browser tool hangs until the dialog is answered: answer it with the tool's dialog handler.

## Change the page or a script

Run the selfcheck on Windows with Edge. It serves made-up forms through stand-ins for `gh` and `tailscale`, so it touches no account:

```powershell
uv pip install playwright
uv run "<skill dir>/scripts/selfcheck.py"
```

- **The page and the server change together.** `assets/form.html` reaches `form.json` and `submit` by relative URL, and `Handler` in `scripts/form.py` holds those routes with their Host and Origin checks.
- **A draft is the user's unsent work.** The page still loads drafts in the shape of its first version, which had no `sigs`. When the storage format changes, the shape it replaces joins them, with a case in the selfcheck beside the ones for a draft with `sigs`, without, and older than the saved answers.
- **`sigs()` in `form.py` decides what counts as a rewording.** A change to what it hashes drops every answer saved so far.
- **A page that stays on "Loading..."** has a script that failed to parse: read the browser's console. The usual cause is named at the top of that script.

# Skills

Agent skills for Claude Code, one folder per skill. A skill's `SKILL.md` is its entry point (its frontmatter `name` and `description` decide when it loads). The rest of the folder holds the scripts, references and assets that skill uses. A `CLAUDE.md` in a folder describes that folder for an agent editing it.

## Skills

| Folder                        | Use it for                                                                                                                                                                                                           |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `arr-api-reference/`          | Sonarr, Radarr, Prowlarr, SABnzbd, qBittorrent, Emby and Bazarr HTTP APIs and on-disk paths                                                                                                                          |
| `audio-tagging/`              | Tagging classical FLAC and MusicBrainz release lookup                                                                                                                                                                |
| `catalog-search/`             | Finding works in commercial catalogs by style or trope; performer filmographies, alias unions, body facts; per-source routing playbook; genre-tag intersections, performer fact cards, splits by studio, tag or year |
| `code-modernization/`         | Kotlin code and build config; Python 3.13 code and `uv` commands; routes by language to one playbook each                                                                                                            |
| `complaints-and-escalations/` | Complaint letters and escalation in India                                                                                                                                                                            |
| `decision-form/`              | Clickable tick-box decision pages                                                                                                                                                                                    |
| `rigorous-debugging/`         | Autonomous root-cause investigation of any bug, service failure, test, build, flake or crash: researches until every alternative is eliminated, then offers and applies the fix; why-traces; binaries without source |
| `dvd-concert-curation/`       | Turning ripped classical and concert DVD folders into full works                                                                                                                                                     |
| `embed-video-dl/`             | Downloading video from embed-based streaming sites when yt-dlp fails                                                                                                                                                 |
| `fast-tests/`                 | Slow or flaky test suites                                                                                                                                                                                            |
| `file-tracker-request/`       | Requests on Redacted and Orpheus                                                                                                                                                                                     |
| `github-create/`              | Issues and PRs on third-party GitHub repositories                                                                                                                                                                    |
| `language/`                   | Synonyms, etymology and word origins                                                                                                                                                                                 |
| `ledger/`                     | Recording non-trivial work                                                                                                                                                                                           |
| `lyric-romanizer/`            | Romanizing and translating non-English lyrics                                                                                                                                                                        |
| `mcp-key-rotation/`           | API key rotation for the keyed web-data MCP servers: `rotate.py` and `vendors.json`, one client entry line in both apps                                                                                              |
| `music-lookup-artists/`       | Music metadata lookup                                                                                                                                                                                                |
| `omc-map/`                    | Routing a task to oh-my-claudecode skills                                                                                                                                                                            |
| `personal-mode-profile/`      | The owner's standing work profile: one topic per chat, agent roles, done on a real file, stop means stop, agent briefs                                                                                               |
| `ps-wizard/`                  | Windows PowerShell setup wizards                                                                                                                                                                                     |
| `re-anchor/`                  | Cross-repo cleanup: one handoff per repo, Fibery and doc drift, drydock migration, branch pruning, re-plan                                                                                                           |
| `research-rigorously/`        | Ledgered, verified research; its Fibery issues live in their own project                                                                                                                                             |
| `shell-gotchas/`              | Shell commands that fail, hang or quote wrong on Windows                                                                                                                                                             |
| `subtitle-triage/`            | Subtitle provenance and sync in Sonarr, Radarr and Bazarr                                                                                                                                                            |
| `web-mcp-routing/`            | Choosing among the web-data MCP servers: tool per job, escalation ladder, route failures, anti-patterns; domain skills own site facts                                                                                |

Other folders:

| Path                 | Contents                                                                                                                                                            |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `spec/`              | The `research-rigorously` link-failures spec and the `mcp-key-rotation` spec: one client entry line per keyed server in both apps                                   |
| `docs/findings/`     | Lessons archived from the Fibery tracker, one file per topic: shell and guards, agent workflow, research and fetch, arr and media, audio and video, pages and forms |
| `.githooks/`         | `pre-commit` hook (see Conventions)                                                                                                                                 |
| `.github/workflows/` | `research-rigorously-selfcheck.yml` and `web-mcp-routing-selfcheck.yml` CI                                                                                          |

## Conventions

- `dprint.json` sets the formatter for JSON, Markdown, YAML, TOML, Python, PowerShell and other text files. It excludes `research-rigorously/references/routing.md`.
- `.githooks/pre-commit` runs `dprint fmt` on the whole repo, then re-stages the files the commit staged. It runs only when a clone sets `core.hooksPath` to `.githooks`.
- `research-rigorously-selfcheck.yml` and `web-mcp-routing-selfcheck.yml` each run their full selfcheck on pull requests and on pushes to `master`; each file holds its own path filter and steps. Neither skill reads the other's files. Run each full suite, not a subset.
- A hook or test that runs nested `git` commands unsets the inherited `GIT_*` variables. After any failed hook, check `core.bare` on the real repo. Why: a nested git test inherited them, hit the real repo and set `core.bare=true`.
- The tracker is Fibery, not GitHub Issues: `Dev/Issue` rows under the `Skills` project (`https://lord-lance.fibery.io/Dev/Project/84`). Write triage and harbor records in an issue's `Dev/Comments` field. Never rewrite `Dev/Description`. Why: GitHub issues were migrated and closed on 2026-12-04, and the owner added `Dev/Comments` for records on 2026-12-13.
- A commit or PR trailer names the model that the session's attribution reminder gives. Why: owner ruling 2026-12-13 (Fibery #675), replacing the conflicting Sonnet and Haiku notes.
- `.gitignore` excludes run state and caches: `.omc/`, `.claude/`, `.rigor/`, `.codegraph/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`.

## For AI Agents

- Open a skill's `SKILL.md` before its folder's other files. Folders carry no nested `CLAUDE.md`: a rule lives in the `SKILL.md`, reference or script header an agent reads when it needs it. Why: nested files were never loaded, so rules kept there went unread.
- The pre-commit hook (`.githooks/`) formats and re-stages the whole repository: run `dprint check` first, inspect the index before committing, and fix a failure instead of passing `--no-verify`.
- A selfcheck workflow triggers only on its path filter: keep each filter in step with the folder names it watches, and run each selfcheck in full, never a subset.
- A spec in `spec/` whose status line reads `proposed` describes a contract not yet implemented. Rewrite a changed decision in place; append no amendment below it.
- Do not hand-edit generated files. `research-rigorously/references/routing.md` is written by `rr.py gen-routing` from the registry.
- After any `bunx skills` operation, check that every pin in `~/.agents/.skill-lock.json` resolves with `git cat-file -e`, and run long `bunx skills` jobs only on a quiet host. Why: interrupted runs wrote pins from a transient clone, leaving most pins at unreachable commits.
- Keep a skill's files inside its own folder. A skill reaches another skill by name, not by a relative path.

## Dependencies

- `dprint`, with plugins pinned in `dprint.json`.
- `uv`, which `research-rigorously` scripts run under.
- Python 3.15, which `mcp-key-rotation` and both selfcheck workflows run on.
- GitHub Actions `actions/checkout`, `actions/setup-python` and `astral-sh/setup-uv` in the selfcheck workflows.

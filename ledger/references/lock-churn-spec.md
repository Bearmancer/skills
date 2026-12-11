Consolidated from the ledger-lock-churn to-spec issue (Done; spec only, no implementation performed). Scope: `LEDGER.md.lock` churn.

## Current truth

- `ledger` uses advisory `LEDGER.md.lock` beside `LEDGER.md`, not `uv.lock`, `bun.lock`, package locks or `.venv`.
- Before an append: absent, create with `session: <id>`, `at: <ISO UTC>`; yours, continue; another session's, wait and re-check, after 10 minutes ask Lance; only Lance clears a foreign lock.
- Lock held for the chat: acquire once at the first write, release once at the end. Reads are not locked. No-op edits count as attempted writes and must not strand the lock.
- `uv cache clean` affects uv cache, not the ledger lock.
- If a repo exists, exclude `LEDGER.md.lock` in `.git/info/exclude`; never commit it. `uv.lock`/`bun.lock` stay tracked.

## 1. High: reduce lock/tool churn

Finding: one append batch split into repeated lock create/remove calls.

- Append the whole batch in one edit/write. Prefer one complete `##` section per append over per-key edits. No lock for reads, searches, no-op checks.
- Non-goals: no atomic filesystem lock manager, no global inter-process lock, no `LEDGER.md` format change, no `uv.lock` purge, no deletion of `AppData\Local\Temp\opencode`.
- Accept: one create/remove pair per batch; no partial per-key duplicates in `LEDGER.md`; `Test-Path` false after append; fewer tool calls; foreign-lock rules unchanged.
- Verify: temp `LEDGER.md`, multi-field append in one batch, assert one create + one remove + `Test-Path`=false; no lock for read-only checks.

## 2. Medium: always release lock on failure

Finding: failed/no-op edits can strand the lock; no `finally` release.

- `try/finally` around the locked append; `finally` removes the lock only if its `session` equals the current session id. Never remove a foreign lock.
- No-op (`oldString == newString`), failed edit, missing `oldString`, invalid path, command failure all release own lock. If the append cannot complete, report failure; do not claim ledger updated.
- Preserve `LEDGER.md`: no `git checkout`, `Remove-Item LEDGER.md`, `git reset --hard`.
- Verify: inject no-op, failed `oldString`, invalid target, exception; own lock removed, foreign lock preserved, `LEDGER.md` intact, result not falsely claimed done.

## 3. Low: clarify temp vs lock vs cache vs project locks

| Thing                                | What it is                  | Correct action                                                                             |
| ------------------------------------ | --------------------------- | ------------------------------------------------------------------------------------------ |
| `LEDGER.md.lock`                     | transient ledger write lock | acquire before append; remove in `finally`; verify absent; never commit                    |
| uv cache (`AppData\Local\uv\cache`)  | uv cache                    | `uv cache clean`/`prune`/`dir`/`size`; not shell `Remove-Item`                             |
| `AppData\Local\Temp\opencode`        | harness temp                | remove known scratch only; no blanket delete                                               |
| `uv.lock`, `bun.lock`, package locks | project lockfiles           | keep tracked                                                                               |
| `.venv` / `venv/`                    | local virtual env           | don't create; don't remove unknown `.venv` without confirmation                            |
| scratch `.py`                        | throwaway probe             | minimal `.py`, `uv run <script.py>`, remove after; no `uv run python`, no `-c`, no PEP 723 |

No-op notes: `uv cache prune` after `uv cache clean` is unnecessary; `uv cache size` experimental warning is not a failure.

## Implementation order

1. Item 2 (try/finally own-lock release + `Test-Path`). 2. Item 1 (one lock per batch). 3. Item 3 wording once names are stable. Follow `writing-for-agents`.

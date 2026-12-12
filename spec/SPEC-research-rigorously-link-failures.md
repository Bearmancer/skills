# Spec: research-rigorously link-failure record — V1

Status: proposed. Covers GitHub issue Bearmancer/skills#16. Issue #15 is deferred (see Out of Scope).

## Objective

Every fetch that fails during a research-rigorously run leaves one durable row with the exact URL and a real HTTP status or a named reason, so failing links can be retested later. Today the record is lost or empty in three places.

Findings from the code (read 2026-12-02):

- `scripts/phases/ship.py:418` `record_link_failure` runs only when a cited URL fails the publish-gate audit. A fetch that fails during ingest and is later replaced by another route never reaches `link-failures.jsonl`.
- `scripts/fetch.py:663` writes `reason=f"{status or '-'} {code or 'failed'}"` when an agent-run fetch returns no `error` object. The row then reads `- failed`: no status, no reason. This is the "no status, no code" in issue rows 1-2.
- Per-fetch rows go to the run's `attempts.jsonl` (`workspace.py:52`), which is deleted after publish (issue gap 1). The Politico URL (row 5) was lost this way.
- `~/.rigor/` does not exist on this host now, so there is no live log to append from.

## Assumptions

1. `link-failures.jsonl` stays under the state root (ADR 0038) and survives topic deletion. A published run deletes `~/.rigor/<topic>/` but not the state-root file itself.
2. Agent-run fetches (`fetch.py:_agent`) are the only route where status can be missing; direct, wayfinder and ocr routes already log `HTTP <n>` or a reason.
3. "Failed" means the ladder returned `ok: false` for that URL on that route, whether or not a later route succeeded.
4. Retesting rows 1-3 needs live network and the owner's Tavily/Exa keys; it is a separate task, not part of this change.

## Tech Stack

Python 3.13, `uv`, the skill's own `scripts/` package (`from scripts import ...`). No new dependency.

## Commands

- Checks: `uv run C:\Users\Lance\Dev\Skills\research-rigorously\rr.py selfcheck`
- Entry point: `uv run C:\Users\Lance\Dev\Skills\research-rigorously\rr.py --help`

## Project Structure

- `research-rigorously/scripts/fetch.py`: fetch ladder, `_log`, `_agent`.
- `research-rigorously/scripts/phases/ship.py`: `recheck_url`, `record_link_failure`.
- `research-rigorously/scripts/workspace.py`: `Layout.link_failures`.
- `research-rigorously/scripts/selfcheck.py`: checks near line 1999 cover the log.
- `research-rigorously/references/design.md`: ADR 0042; add a new ADR for the change.

## Code Style

Follow `code-modernization` (Python playbook): pathlib, fewest lines, no comments. Rows are one JSON object per line, ASCII-escaped, as today:

```python
{"url": url, "topic": topic, "date": stamp, "routes": [{"route": "...", "status": "error", "code": "403"}]}
```

## Testing Strategy

`selfcheck.py` only, no new framework. Add checks that:

- an agent fetch returning `ok: false` with no `error` object yields a row whose reason is not `- failed`;
- a failed fetch whose URL later succeeds on another route still appends one row to `link-failures.jsonl`;
- the file survives topic deletion after publish.

## Boundaries

- Always: log the exact URL string that was requested; keep rows append-only; run `selfcheck` before commit; stage by explicit path.
- Ask first: changing the row schema in a way that breaks existing rows; adding a dependency; touching `registry/registry.yaml`.
- Never: record a fetch as `read` without a real fetch (memory 546); read `~/.secrets`; delete `link-failures.jsonl` in cleanup.

## Success Criteria

1. Every `ok: false` fetch in a run appends one row to `link-failures.jsonl` with `url`, `topic`, `date`, `route`, and one of: numeric HTTP status, or a reason string such as `paywall`, `robot-check`, `timeout`, `no archived snapshot`.
2. No row carries `- failed` or an empty status and reason together. When the agent gives neither, the row says `no status from agent` and names the route.
3. The log is not touched by topic cleanup after publish.
4. `selfcheck` passes with the three new checks.
5. Issue #16 checklist items 1 and 2 are ticked with the commit hash; items 3 and 4 stay open.

## Out of Scope (Deferred)

- Retest issue rows 1-3 through the other ladder routes: needs live keys and network; its own task.
- Backfill rows 1-6 into the log: the Bernie run's `attempts.jsonl` is gone; the issue table stays the record.
- #15 rigorous-interview: no skill exists; `interview-me` is the stopgap. Deferred until the owner schedules it. If scheduled: planning invokes the interview and holds no interview rules; batches of up to 12; one concern per question.
- Fixing the sites themselves (politifact, NYT paywall, politico 403).

## Open Questions

1. Log at fetch time only, or keep the gate-time write as well? Recommended: both, with the gate row noting `gate` as the source, so a cited-but-dead link is distinguishable from an abandoned one.
2. Should rows for URLs that later succeeded be marked `later: ok`? Recommended: yes, one extra field, filled at publish.
3. Issue #15: you said "research rigorously is probably the new skill". Do you mean the interview work moves into `research-rigorously`, or only that #16's skill is `research-rigorously` and #15 stays deferred? This spec assumes the second.

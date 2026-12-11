# devices

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

One snapshot document per machine that runs part of the arr stack. Each holds that machine's identity, services, ports, binds and login details as observed on a given date.

## Key Files

| File         | Description                                                                                |
| ------------ | ------------------------------------------------------------------------------------------ |
| `desktop.md` | Snapshot of the desktop; the layout that new device documents follow                       |
| `laptop.md`  | Snapshot of the laptop; its header says it was not refreshed, so treat its values as leads |

## For AI Agents

- A snapshot is a lead, not current state. Re-fetch with `../device-fetch.md` before a change that depends on a value.
- A new device document follows the layout of `desktop.md` and carries a snapshot date, as `device-fetch.md` requires.
- Each document lists its own values. Do not copy a value from one device document into another.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.

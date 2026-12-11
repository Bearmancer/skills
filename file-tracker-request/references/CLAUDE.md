# references

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Form contracts, browser mechanics, and failure history for posting requests on the RED and OPS trackers.

## Key Files

| File               | Description                                                                                      |
| ------------------ | ------------------------------------------------------------------------------------------------ |
| `redacted.md`      | RED request form: URL, fields, and value maps                                                    |
| `orpheus.md`       | OPS request form: URL, fields, and value maps                                                    |
| `browser-fill.md`  | Browser injection and readback for the request form; fill immediately after the payload is built |
| `description.md`   | Contents block, closing block, and retrofitting an existing description                          |
| `failure-modes.md` | Past failures, each with the rule that prevents it                                               |

## For AI Agents

- Read `failure-modes.md` before filling, and when a fill, search or submit misbehaves.
- Site value maps appear in both the site file and `scripts/build_payload.py`. Change them together, as the parent `CLAUDE.md` states.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.

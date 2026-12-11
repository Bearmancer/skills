# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Python and browser-JS tools that turn an album spec into RED and OPS request payloads, fill the request form, and check the posted request.

## Key Files

| File                    | Description                                                                                                                        |
| ----------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `build_payload.py`      | Lints a spec and writes `<catno>.<site>.json` payloads; holds role, release-type, format, bounty-tier, tag and closing-block rules |
| `format_contents.py`    | Renders the `Contents:` block from the tracker extract JSON and an optional performers map                                         |
| `make_bundle.py`        | Packs a payload with `fill_request.js` and `verify_request.js` into one bundle JSON                                                |
| `serve_payload.py`      | Serves a JSON file on loopback for the browser fill step                                                                           |
| `fill_request.js`       | Browser script that fills the request form from the stashed payload and writes a readback to `#__fill_result`                      |
| `verify_request.js`     | Browser script that diffs the posted request's tag and artist links against the payload into `#__verify_result`                    |
| `test_build_payload.py` | Checks `build_payload.py` against the past defects and the happy path                                                              |

## For AI Agents

- `make_bundle.py` reads `fill_request.js` and `verify_request.js` from its own directory by those names, and refuses a payload without `tag_list`. Renaming either script or bypassing `build_payload.py` breaks the bundle.
- `fill_request.js` repeats the tag, `classical` and artist-name lint from `build_payload.py` so a hand-made payload fails in the browser too. Change a lint rule in both.
- `format_contents.py` reads `works[].cd` and `works[].works[].composer/work`, the shape defined in `../../music-lookup-artists/references/extract.md`. Change the shape in both places.
- `test_build_payload.py` imports `bounty_bytes`, `check`, `norm_tag`, `payload` and `tag_string` from `build_payload.py`; renaming any breaks it.
- `serve_payload.py` reads the file once at start, so restart it after a rebuild; the reason is in `../references/browser-fill.md`.
- Scripts run as `uv run <file.py> <args>` and write files through `pathlib`; the host blocks raw `open()` and other run forms (`../references/browser-fill.md`).

## Dependencies

- Python standard library only.
- The JS files run in the page's browser context, through the `browse` tool.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.

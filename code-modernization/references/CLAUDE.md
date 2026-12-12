# references

**Parent context:** `../CLAUDE.md`

## Purpose

The per-language playbooks and their detail notes.

## Key Files

| File                        | Description                                                                                      |
| --------------------------- | ------------------------------------------------------------------------------------------------ |
| `kotlin.md`                 | Kotlin playbook                                                                                  |
| `python.md`                 | Python playbook                                                                                  |
| `kotlin/language.md`        | Language antipatterns, each with its tier (stable, experimental, or flagged)                     |
| `kotlin/stdlib.md`          | Removed and obsolete standard-library APIs, and their replacements                               |
| `kotlin/build-tooling.md`   | Antipatterns in Gradle, Maven, KGP, the Compose plugin, and Kotlin Multiplatform build setup     |
| `kotlin/web-wasm-native.md` | Antipatterns for Kotlin/JS, Wasm, Native, and multiplatform code                                 |
| `kotlin/version-gates.md`   | Dated release timeline and stability tiers; decide the tier here before you write a pattern      |
| `python/host.md`            | Measured uv and interpreter facts, with the date and source of each; read on environment trouble |

## For AI Agents

- Read `kotlin/version-gates.md` before choosing a Kotlin form for a target. Refresh its timeline when the target compiler moves.
- The Kotlin playbook, `kotlin/` notes and the scanner rules describe the same replacements. Change them together.
- Put Python host measurements in `python/host.md`, not in `python.md`. Re-measure before you edit a claim, and keep the measurement beside it.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.

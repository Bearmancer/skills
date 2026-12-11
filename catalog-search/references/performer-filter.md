# Performer filter: auto-eliminate by who is in the work

## Destination

A fail-open filter. A work is dropped only on proof. Every unknown is HOLD for manual review. Write evidence and a timestamp for every verdict.

## Rule modes (pick one before running)

- `scene_any`: eliminate when every scene contains at least one enhanced performer. Default.
- `cast_all`: eliminate only when every female performer in every scene is enhanced. Stricter.

```text
for each work:
  if compilation: EXCLUDE separately
  if scenes unknown, any scene cast unknown, or any scene has zero female performers: HOLD
  each female performer is fake, natural or unknown (conflict counts as unknown)
  scene_any:
    if some scene has every performer known and none fake: KEEP
    if some scene has no fake performer (so it holds an unknown): HOLD
    else: ELIMINATE
  cast_all:
    if any performer is natural: KEEP
    if any performer is unknown: HOLD
    else: ELIMINATE
```

A performer is fake only when `final_boobs` is `fake` (status `agree` or `single`). `conflict` and `unknown` are never fake and never natural, so they can only produce HOLD, never ELIMINATE.

Mixed scenes, with enhanced and natural performers together, get flagged for review under `scene_any`.

## Scenes

- Prefer scene records linked to the work: StashDB scenes, or IAFD Scene Breakdown tables. IAFD had breakdowns on 1,040 of 1,071 titles for one studio.
- No breakdown: record one scene only when exactly one female performer appears; otherwise set `scenes_unknown` and HOLD.
- Male and trans performers are excluded from the check. Decide trans handling explicitly.
- Never infer from cup size, title, or a generic tag such as big-bust.

## Attribute sources, in trust order

1. StashDB `breast_type`. Query:
   `{ searchPerformers(term: "<name>") { performers { name breast_type cup_size band_size } } }`
   Endpoint `https://stashdb.org/graphql`, header `ApiKey: <key>`. Field names are snake_case. `aliases` is a list of strings. `breast_type` is `BreastTypeEnum` with values `NATURAL`, `FAKE`, `NA` (introspection needs no key). The key is the User environment variable `STASHDB_API_KEY`. A process started before it was set does not inherit it, so print `!!process.env.STASHDB_API_KEY` first and restart the host if false. Without a key every data query answers `not authorized` (HTTP 200). Verify with `{ me { name } }`.
   Match by alias and URL, never by name alone: searching `A.J. Applegate` returns nine unrelated performers.
2. FreeOnes bio text, then Babepedia, as cross-checks. Two sources that agree give `agree`; a single source gives `single`; a disagreement gives `conflict` and no final value; neither source gives `unknown`.

Do not compare band size. Measured on 1,572 GFF names: real or fake agreed on 1,267 and conflicted on 62; the cup letter agreed on only 960 and conflicted on 325, often by one letter (D/DD). So the real-or-fake flag is the usable signal and cup is approximate; never filter on cup. Neither site dates the flag, so a past change is invisible; record that limitation.

## Roster pipeline (studio level)

1. Crawl the studio's title list from the IAFD studio page, then each title's cast and Scene Breakdown.
2. Resolve performer gender; drop men.
3. Run `scripts/fetch-resumable.mjs freeones ...`, then `babepedia ...`, into separate resumable files.
4. Run `scripts/cups.mjs <roster.json> <outdir>`. It writes `cups.csv` (final value, status, per-source cup and flag, URLs) and `cups-report.md` (counts, every conflict, the unknown-in-both list, duplicate roster names).
5. Done when row counts match the roster, unknowns are recorded and nothing was guessed.

Before step 4, confirm each input file has the roster's row count, the keys the cross-check expects, and a modified time later than its fetch process. Two sessions once wrote different shapes to the same file.

## Calibration

Label 20 works: 10 all-enhanced and 10 with a natural performer. ELIMINATE precision must be 100 percent; report recall, do not force it. One false positive disables auto mode and becomes a regression case. Re-run after source edits.

## Schema

```sql
works(code, title, scene_coverage)
scenes(work_code, scene_no, cast_known)
performers(id, stashdb_id, name, aliases, breast_type, source, confidence, verified_at)
scene_performers(scene_id, performer_id)
decisions(work_code, verdict, mode, reason, evidence, run_at)
```

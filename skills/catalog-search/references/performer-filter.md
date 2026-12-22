# Performer filter: drop a work by who is in it

The filter is fail-open: a work goes only on proof, and everything unknown is HOLD for the user to look at. A wrongly dropped work is never seen again, so it costs more than any number of holds. Each verdict carries its reason, the evidence and the time.

## Verdicts

A performer is `fake` or `natural` only when a source says so and none disagrees: `final_boobs` in `cups.csv`, or StashDB's `breast_type`. Every other status (`conflict`, `noted`, `unknown`, `unfetched`) is unknown. Cup size, a title and a tag such as big-bust are never evidence.

Ask for the mode when the request does not settle it:

- `scene_any`, the default: every scene has at least one enhanced performer.
- `cast_all`, stricter: every female performer in every scene is enhanced.

```text
for each work:
  compilation: EXCLUDE, listed apart
  scenes unknown, a scene's cast not fully known, or a scene with no female performer: HOLD
  scene_any:
    a scene where every performer is natural: KEEP
    else a scene with no fake performer (so someone in it is unknown): HOLD
    else: ELIMINATE; flag the work when a scene has both kinds
  cast_all:
    a natural performer: KEEP
    else an unknown performer: HOLD
    else: ELIMINATE
```

Men are left out of the check. Ask the user how to treat trans performers before the run.

## Scenes

Use scene records tied to the work: StashDB scenes, or the Scene Breakdowns table of an IAFD title page, which most studio titles have. An unnamed person in a breakdown (`girl`, `Unknown Female`) means that the scene's cast is not known. With no breakdown, a work with exactly one female performer is one scene; any other is scenes unknown.

## Where the flag comes from, most trusted first

On a performer's card, give the most trusted value first and list the others beside it. For a verdict, a disagreement is unknown whoever is trusted more.

1. **StashDB.** `POST https://stashdb.org/graphql` with the header `ApiKey`, from the user environment variable `STASHDB_API_KEY`:

   ```graphql
   { searchPerformers(term: "<name>") { performers { id name aliases breast_type cup_size band_size urls { url } } } }
   ```

   `breast_type` is `NATURAL`, `FAKE` or `NA`, and `NA` is unknown. Match on an alias or a URL, never on the name alone: a search returns several people. An account needs an invite, so with no key go on to source 2. Check the key with `{ me { name } }`; without one, every query answers `not authorized` with status 200. A process that started before the variable was set does not have it, so restart the host when the variable is empty.

2. **FreeOnes and Babepedia,** cross-checked by the scripts below. The top of `cups.mjs` says what each status means.

The two sites disagree on the flag for about 1 name in 20, and on the cup far more often, mostly by one letter. So the flag is usable, the cup is approximate, and no filter uses the cup. Neither site dates its flag: say so in the report.

## A studio's roster

1. Read the studio's title list on IAFD, then each title's cast and scene breakdown.
2. Settle each performer's gender and drop the men. Write the rest as `roster.json`, an array of `{ "name": ... }`.
3. Run `bun scripts/fetch-resumable.mjs freeones roster.json <outdir>`, then the same with `babepedia`. Repeat each until it exits 0 with nothing missing, and settle a warning that few names have a page or a flag before you go on: with one site gone quiet, the other's word stands unchecked. A name that still fails on the third run stays unknown: list it. Run one process per site's file at a time.
4. Run `bun scripts/cups.mjs roster.json <outdir>`. It prints each input's row count and modified time: check that both are from this run. Read the conflicts and the notes in `cups-report.md`; they are the names worth settling by hand.

Done when every name has an answer or is listed as unknown, and no value was guessed.

## Calibrate before it runs alone

Label 20 works by hand, 10 all-enhanced and 10 with a natural performer. Every ELIMINATE must be right; report recall as it is. One wrong elimination turns the automatic run off and joins the labeled set. Run the set again when a source or a rule changes.

## Tables

```sql
works(code, title, scene_coverage)
scenes(work_code, scene_no, cast_known)
performers(id, stashdb_id, name, aliases, breast_type, source, confidence, verified_at)
scene_performers(scene_id, performer_id)
decisions(work_code, verdict, mode, reason, evidence, run_at)
```

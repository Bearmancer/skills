# Performer filter: drop a work by who is in it

The filter is fail-open: a work goes only on proof, and everything unknown is HOLD for the user to look at. A wrongly dropped work is never seen again, so it costs more than any number of holds. Each verdict carries its reason, the evidence and the time.

## Verdicts

A performer is `fake` or `natural` only when a source says so and none disagrees. The sources are `final_boobs` in `cups.csv` and, with a key, StashDB's `breast_type`. StashDB may settle a performer whom both sites leave `unknown`; it cannot settle a `conflict`, `noted`, `moved` or `unfetched`, and where it contradicts `final_boobs` the performer is unknown. So is a performer with no record at all. Cup size, a title and a tag such as big-bust are never evidence.

Take the mode from the request, and `scene_any` when it does not say. Name the mode in the report:

- `scene_any`: every scene has at least one enhanced performer.
- `cast_all`, stricter: every female performer in every scene is enhanced.

```text
for each work:
  compilation: EXCLUDE, listed apart
  scenes unknown, a scene with someone unnamed, or a scene with no female performer: HOLD
  scene_any:
    a scene where every performer is natural: KEEP
    else a scene with no fake performer (so someone in it is unknown): HOLD
    else: ELIMINATE
  cast_all:
    a natural performer: KEEP
    else an unknown performer: HOLD
    else: ELIMINATE
```

Under `scene_any`, flag every work that has a scene with both kinds for review, whatever its verdict.

Men are left out of the check. When the roster has trans performers, ask the user before the run how to treat them.

## Scenes

Use scene records tied to the work: StashDB scenes, or the Scene Breakdowns table of an IAFD title page, which most studio titles have. An entry such as `girl` or `Unknown Female` in a breakdown is someone unnamed. With no breakdown, a work with exactly one female performer is one scene; any other is scenes unknown. So is a work whose list has gaps: a woman of the cast who is in no listed scene, or fewer scenes listed than the work has.

## Where the flag comes from, most trusted first

On a performer's card, give the most trusted value first and list the others beside it. For a verdict, a disagreement is unknown whoever is trusted more.

1. **StashDB.** `POST https://stashdb.org/graphql` with the header `ApiKey`, from the user environment variable `STASHDB_API_KEY`:

   ```graphql
   { searchPerformers(term: "<name>") { performers { id name aliases breast_type cup_size band_size urls { url } } } }
   ```

   `breast_type` is `NATURAL`, `FAKE` or `NA`, and `NA` is unknown. Match on an alias or a URL, never on the name alone: a search returns several people. An account needs an invite. Without a key, every query answers `not authorized` with status 200. See whether the variable is there without printing it, `bun -e "console.log(!!process.env.STASHDB_API_KEY)"`: a process that started before it was set answers false until the host is restarted. Then check the key with `{ me { name } }`.

2. **FreeOnes and Babepedia,** cross-checked by the scripts below. The top of `cups.mjs` says what each status means.

The two sites disagree on the flag for about 1 name in 20 and on the cup far more often, so no filter uses the cup. Carry the limits that `cups-report.md` states into your own report.

## A studio's roster

1. Read the studio's title list on IAFD, then each title's cast and scene breakdown.
2. Settle each performer's gender and drop the men. Write the rest as `roster.json`, an array of `{ "name": ... }`.
3. From this skill's folder, run `bun scripts/fetch-resumable.mjs freeones <roster.json> <outdir>`, then the same with `babepedia`. Repeat each until `missing` is 0. Then settle what it warns of by opening the pages that it names: with one site gone quiet, the other's word stands unchecked. A site may simply not cover the roster, and the exit then stays 1. That is settled only when the script, run in another folder on one performer whose page you have opened on that site, finds that page. A short roster gets no warning, so open one page by hand. A name that has failed three times stays unknown: list it. Run one process per site's file at a time.
4. Run `bun scripts/cups.mjs <roster.json> <outdir>`. It prints each input's row count and modified time: check that both are from your own fetch. Read the conflicts, the notes and the names that landed on another name in `cups-report.md`: they are worth settling by hand. A page of another name counts only when the roster's name is among its aliases. Then put the page's name in the roster, run steps 3 and 4 again, and use the new row's `final_boobs` for both names, unless a flag or a note in either row disagrees: then both are unknown. A one-word name, or one that several performers share, is unknown too until the page's aliases, years or credits fit the work.
5. With a StashDB key, look every name up there too and note where it fills an unknown or contradicts the sites.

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

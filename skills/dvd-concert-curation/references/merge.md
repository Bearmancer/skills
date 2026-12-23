# Merge movement files into works

`curate.py` does this in two runs. The plan joins each file to its chapter in `tags.json`: `T<tt>-<cc> - …` is chapter `cc` of `title <tt>.mkv`, a bare `NN - …` is chapter NN of the one title that has it, and a file that is a title of one chapter (`A1_t00.mkv`, …) is that chapter. Titles of one chapter that follow each other can be the movements of one work.

```powershell
uv run scripts/curate.py plan '<folder>' --out '<records>\<disc>\plan.json' --work-in '<staging>\<disc>' --publish-to '<library>\Classical\<disc folder>' --spoken-to '<spoken>\Extras\<person>'
uv run scripts/curate.py merge '<records>\<disc>\plan.json' --approved-by '<who said yes>' --delete-sources
```

1. **Read the plan with the user:** each work's name and chapters, every `MISSING`, the flags, where each file goes, and what is `in no work`. `UNCLASSIFIED` and `VIOLATION` lines make it unusable.
2. **Correct a wrong value** with `--research overrides.json`, never in `tags.json`: `{"title 01.mkv|2": {"performance_year": 1975}}`, keyed by title file and chapter. Plan again.
3. **Merge.** Without `--delete-sources` nothing is deleted. A plan holds only as long as the files and `tags.json` are what it was made from; otherwise plan again and ask again.

- **A movement is missing** and the disc is still there: MakeMKV rips whole titles, so rip that title and cut all of its works from it, as [cut.md](cut.md) says.
- **Songs:** `--songs` names each by its artist.
- **A trailer** is dropped: the plan names it and it stays on disk until the user says that it goes.

## Then the disc

The merge leaves the disc, a trailer and a whole-title rip where they are.

- **The disc and the trailer** go with one more manifest of [cut.md](cut.md#the-manifest): `folder` is the folder of the rips, `outputs` is empty, `preVerifiedNote` names the merge's run log, the trailer stands in `deleteAfterVerify` with a `loss` for its title, and `discTitles` names the works by their full paths in the library.
- **A whole-title rip** is a source: move it beside its works and prove it there, as [Finished works](cut.md#finished-works) says.

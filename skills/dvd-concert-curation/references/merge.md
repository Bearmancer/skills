# Merge movement files into works

`curate.py` does this in two runs. The plan joins each file to its chapter in `tags.json` by name: `T<tt>-<cc> - …` is chapter `cc` of `title <tt>.mkv`, and a bare `NN - …` is chapter NN of the one title that has it. MakeMKV files with one movement each (`A1_t00.mkv`, …) have no such name: once research has said which chapter each one is, rename them to `NN - <movement>.mkv`.

```powershell
uv run scripts/curate.py plan  "<folder>" --publish-to "<library>\Classical\<disc folder>" --out plan.json
uv run scripts/curate.py merge "<folder>" --manifest plan.json --out-dir "<staging>\<disc>" --approved-by "<who said yes>" --delete-sources
```

Keep `plan.json` outside `<staging>`: its run log lands beside it and is the proof of the run.

1. **Read the plan with the user:** each work's name and chapters, `missing`, the flags, and what it leaves in no work. `UNCLASSIFIED` and `VIOLATION` lines make it unusable.
2. **Correct a wrong value** with `--research overrides.json`, keyed `"<title_file>|<chapter>"`, never in `tags.json`. Plan again.
3. **Merge.** The works go to the library folder that the plan names. Without `--delete-sources` nothing is deleted. A plan holds only as long as the files and `tags.json` are what it was made from; otherwise plan again and ask again.

Trailers are dropped: the plan names them and they stay on disk. Delete them on the user's word.

## Re-cut from the kept title rip

When `title NN.mkv` is still there, its single cut replaces the joins of a merged work. Plan with `--strategy b --manifest plan.json --out plan-b.json`, then merge into another folder with `plan-b.json`. Each cut must match the merged work in name, chapters, titles and length. This deletes nothing.

## Leftover clips

MakeMKV leaves short titles (`A1_t00.mkv`) beside finished works.

```powershell
uv run scripts/curate.py vacuum plan  "<folder>" --manifest <plan of its works> --out vacuum.json
uv run scripts/curate.py vacuum apply "<folder>" --plan vacuum.json --approved-by "<who said yes>"
```

Show the user the list first: a clip can be the only copy of a bonus. It keeps a clip that the plan names, and a folder that holds nothing but clips. `apply` stops when a file is new since the list, or when a work of the plan has no passing row in the run log or another size than there.

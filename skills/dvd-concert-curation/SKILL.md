---
name: dvd-concert-curation
description: "Turn rips of concert and opera discs (DVD, Blu-ray) into a library with one checked, chapter-named MKV per work, planned from the folder's tags.json: rip the disc, cut whole-disc or whole-title files, merge per-movement rips, name and file the works and the bonuses, audit the library, and prove that nothing is lost before a source or a disc is deleted. Needs the PC."
---

# Concert discs to full works

The library keeps one MKV per work, with its movements as chapters, and nothing else. A **source** is whatever a work comes out of: the original disc, a whole-title rip, movement files.

## Rules

- **Proof before deletion.** A source goes only by the script that proved it, in the same run: every packet of it is in a work, every title of its disc is accounted for, and the works are in the library. Never delete one by hand or by a script of your own. A check that can't run is a stop.
- **Stop, don't repair.** The first failure stops the folder and keeps every source. Find the cause, then run again: a work that is there is checked again, never overwritten, so look at a work that failed and move it to `<records>\<disc>\`. It can go once a run has passed.
- **The user decides** a loss, a fault in a rip, a rename, a list of files to delete, and an identity that the evidence leaves open. Name what is visible; never guess a work, a performer or a date. A reason in a manifest is written once they have decided: until then leave it out, and the run refuses that row.
- **The disk is the truth.** A ticket, a handoff or an earlier report is a claim: stat its files before you act on it.
- **One at a time.** One disc in staging, one writer per folder, one heavy job per volume. A full or busy volume queues the disc; the work never moves to another drive.
- **A step is a script's exit code.** Follow a background run to its end and read its last line. A cheaper model may start runs and read logs; a failed check is judged by the lead.

## Places

| Name        | Where                                                                                                                                                                                                                 |
| ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `<library>` | `DVD_LIBRARY`. Works in `Classical\` or `Pop\`, discs and rips that wait in `Raw\`, nothing loose at the root                                                                                                         |
| `<spoken>`  | `DVD_SPOKEN`, the spoken-word library                                                                                                                                                                                 |
| `<staging>` | `DVD_STAGING`, else `%TEMP%\dvd-staging`. One subfolder per disc, named like the disc's folder. New files are made here; only new cuts for [finished works](references/cut.md#finished-works) are made in the library |
| `<records>` | `%USERPROFILE%\dvd-curation`. One subfolder per disc for its manifest, its plan and their run logs                                                                                                                    |

When a variable isn't set, ask for the folder and give the user the line that sets it: `[Environment]::SetEnvironmentVariable('DVD_LIBRARY', '<folder>', 'User')`. A shell that is already open doesn't see it, so set `$env:DVD_LIBRARY` there too.

## Steps

Scripts run as `uv run scripts/<name>`; each one's header says what it takes and what its exit codes mean. Put paths in single quotes, with `'` doubled: names hold apostrophes and curly quotes, and PowerShell takes a curly one for a straight one.

1. **Ready.** `preflight.py <disc folder>` before each heavy step, on every run. _Done when_ it exits 0.
2. **List the disc.** Every title of it that `disc.py` prints, the short ones too: see [The disc's titles](references/cut.md#the-discs-titles). Count discs and files in all subfolders, never from a top-level listing. _Done when_ each title is in a rip, or on the list of losses that the user accepted by name. Movement files whose disc is gone have no list: go on.
3. **Research.** `tags.json`, in the folder of the rips, says what each chapter is; the music-lookup-artists skill fills it. It comes before file names and the web. Nobody edits it by hand, apart from what [filing.md](references/filing.md) names. _Done when_ every chapter of every title has an entry, or a flag for the user.
4. **Plan** by the shape of the rip, with names from [naming.md](references/naming.md):

   | The folder holds                                                         | Read                                                                                    |
   | ------------------------------------------------------------------------ | --------------------------------------------------------------------------------------- |
   | Whole-disc or whole-title files                                          | [cut.md](references/cut.md)                                                             |
   | One file per movement                                                    | [merge.md](references/merge.md)                                                         |
   | Both                                                                     | [cut.md](references/cut.md): one cut has no joins, and the movement files go as `clips` |
   | Finished works, and beside them their source, their disc or `_tNN` clips | [cut.md](references/cut.md#finished-works)                                              |

   _Done when_ every chapter is in one work, every bonus has its place in [filing.md](references/filing.md), and the user has settled each open question.

5. **Run it.** When it stops, read [checks.md](references/checks.md) before you touch anything. _Done when_ the last line is `FOLDER PASS`.
6. **Close.** Put scans that stayed beside the disc into `Scans\` of its library folder, and set the flags of [filing.md](references/filing.md) in the `tags.json` there. Then run `namecheck.py` on every folder that held the disc's files and still exists, `namecheck.py --library` on `<library>\Classical` or `<library>\Pop`, `filings.py`, and `closecheck.py` on the files and sizes that you name in the tracker. Record the user's decisions there. _Done when_ `closecheck.py` exits 0 and the others find nothing in this disc's folders and no more than before elsewhere.

A disc that a download client still holds: settle its state through the arr-api-reference skill before a manifest names it.

An audit, a rename or a move in the existing library starts at [filing.md](references/filing.md). After an update of ffmpeg or MKVToolNix, run `selfcheck.py` before the next disc.

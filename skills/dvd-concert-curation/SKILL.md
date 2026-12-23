---
name: dvd-concert-curation
description: "Turn rips of concert and opera discs (DVD, Blu-ray) into a library with one checked, chapter-named MKV per work: cut whole-disc or whole-title files, merge per-movement rips, name and file the works and the bonuses, audit the library, and prove that nothing is lost before a source or a disc is deleted. Needs the PC."
---

# Concert discs to full works

The library keeps one MKV per work, with its movements as chapters, and nothing else. A **source** is whatever a work comes out of: the original disc, a whole-title rip, movement files.

## Rules

- **Proof before deletion.** A source goes only by the script that proved it, in the same run: every chapter and second of it is in a checked work, every title of its disc is accounted for, and the works are in the library. Never delete one by hand or by a script of your own. A check that can't run is a stop.
- **Stop, don't repair.** The first failure stops the folder and keeps every source. Find the cause, then run again: a work that is there is checked again, never overwritten, so a work that failed stays in the way until you have looked at it and moved it.
- **The user decides** a loss, a folder rename, a list of files to delete, and an identity that the evidence leaves open. Name what is visible; never guess a work, a performer or a date.
- **The disk is the truth.** A ticket, a handoff or an earlier report is a claim: stat its files before you act on it.
- **One at a time.** One disc in staging, one writer per folder, one heavy job per volume. A full or busy volume queues the disc; the work never moves to another drive.
- **A step is a script's exit code.** Follow a background run to its end and read its last line. A cheaper model may start runs and read logs; a failed check is judged by the lead.

## Places

| Name        | Where                                                                                                                                             |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `<library>` | `DVD_LIBRARY`. Works in `Classical\` or `Pop\`, sources that wait for their split in `Raw\`, nothing loose at the root                            |
| `<spoken>`  | `DVD_SPOKEN`, the spoken-word library                                                                                                             |
| `<staging>` | `DVD_STAGING`, else `%TEMP%\dvd-staging`. One subfolder per disc, named like the disc's folder. All heavy work happens here, never in the library |

When a variable isn't set, ask for the folder and give the user the line that sets it: `[Environment]::SetEnvironmentVariable('DVD_LIBRARY', '<folder>', 'User')`.

## Steps

Scripts run as `uv run scripts/<name>`; each one's header says what it takes and what its exit codes mean.

1. **Ready.** `preflight.py <disc folder>` before each heavy step, on every run. _Done when_ it exits 0.
2. **List the disc.** Every title of it with its length, the short ones too: see [The disc's titles](references/cut.md#the-discs-titles). Count discs and files in all subfolders, never from a top-level listing. _Done when_ each title is in a rip, or on the list of losses that the user accepted by name.
3. **Research.** The folder's `tags.json` says what each chapter is; the music-lookup-artists skill fills it. It comes before file names and the web. Nobody edits it by hand except its `flags`. _Done when_ every chapter of every title has an entry, or a flag for the user.
4. **Plan** by the shape of the rip, with names from [naming.md](references/naming.md):

   | The folder holds                                          | Read                                           |
   | --------------------------------------------------------- | ---------------------------------------------- |
   | Whole-disc or whole-title files                           | [cut.md](references/cut.md)                    |
   | One file per movement (`Ttt-cc - …`, `NN - …`)            | [merge.md](references/merge.md)                |
   | Finished works, and beside them the file they came out of | [cut.md](references/cut.md)                    |
   | Finished works, and beside them small `_t0N` clips        | [merge.md](references/merge.md#leftover-clips) |

   _Done when_ every chapter is in one work and the user has settled each open question.

5. **Run it.** Cut or merge in `<staging>`, checked, published and deleted in that one run. When a check fails, read [checks.md](references/checks.md) before you touch anything. _Done when_ the last line is `FOLDER PASS`.
6. **File the rest.** Talks, documentaries and other bonuses go to `<spoken>`, each with a flag: [filing.md](references/filing.md). _Done when_ every file of the disc has its place.
7. **Close.** `namecheck.py` on every folder that held the disc's files, the raw, staging and bonus folders included; `namecheck.py --library <library>\Classical`; `filings.py`; and `closecheck.py` on the files and sizes you name in the tracker. Record the user's decisions there, not in a file. _Done when_ all four exit 0.

A disc that a download client still holds: settle its state through the arr-api-reference skill before a manifest names it.

An audit, a rename or a move in the existing library starts at [filing.md](references/filing.md).

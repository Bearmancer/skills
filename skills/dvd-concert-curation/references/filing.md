# Filing and audits

There are two classes, music and spoken. An intro or outro is part of its work. Anything spoken that stands alone goes to `<spoken>`, named as [naming.md](naming.md) says:

| File                                 | Folder                          |
| ------------------------------------ | ------------------------------- |
| A whole programme                    | `<spoken>\Video\<person>\`      |
| Anything that came as a disc's bonus | `<spoken>\Extras\<person>\`     |
| An interview that came by itself     | `<spoken>\Interviews\<person>\` |
| A rehearsal film that came by itself | `<spoken>\Rehearsals\`          |

## What is written by hand in tags.json

`flags`, and after a rename `title_file`. A changed `tags.json` makes an open plan void, so set flags before you plan or after you delete.

| `key`                  | When                                               | `detail`                                     |
| ---------------------- | -------------------------------------------------- | -------------------------------------------- |
| `nonMusicRelocated`    | A spoken file went to `<spoken>`                   | Its new path below `<spoken>`, and the proof |
| `nonMusicDupesRemoved` | A copy was removed                                 | The path of the copy that stays              |
| `lossAccepted`         | The user accepted that a title of the list is lost | `<title_file>; <who accepted it>`            |

## Audit

`filings.py` compares both libraries with every `tags.json`, and `namecheck.py --library <library>\Classical` checks the names. Both only read. Look at the file itself before you act on a finding, and delete only through a manifest of [cut.md](cut.md#finished-works).

| Finding                                                        | What to do                                                                                                          |
| -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| A title filed under another name                               | Add `nonMusicRelocated` for a move. After a rename, write the new name into `title_file`                            |
| A title with no file anywhere                                  | Search both libraries, `Raw\` and staging by length, and the whole-disc files, before you ask the user about a loss |
| `lossAccepted` on a title whose file exists                    | Look at the file; when it is the title, remove the flag                                                             |
| Non-music filed in the library                                 | A move to `<spoken>`, with its flag                                                                                 |
| Filed in both libraries                                        | Compare the SHA-256 of the two. The spoken one stays; the other is a clip for `deleteAfterVerify`                   |
| `repeats sibling files`, `default name`                        | A source or a clip that was left: [Finished works](cut.md#finished-works)                                           |
| `disc structure left`, `disc image file left`                  | A disc that was left: the same                                                                                      |
| A folder with media and no `tags.json`                         | Research, step 3 of the skill                                                                                       |
| `title differs from filename`                                  | Write both titles as [checks.md](checks.md#tools) says, once you know that the file name is the right one           |
| A key or nickname, no recording years, a path that is too long | A rename, below                                                                                                     |
| `folder holds only images`                                     | Scans that belong into `Scans\` of their disc's folder                                                              |
| `unreadable`, or a file that ffprobe can't read                | A damaged file: tell the user, and look for its source                                                              |

## Rename or move what is filed

Show the user a list with the old and the new name of each folder and file, and act on their yes:

1. Rename the folders, then the files.
2. When only a key or a nickname went, the stored titles may stay. After any other rename, write both titles anew.
3. Write each new file name into `title_file`.
4. `uv run scripts/sync-disc.py report '<library>\Classical' '<records>\journal-<n>.jsonl'`, then `apply` with the same words and a new journal. It gives each `disc` field its folder again. A report that lists nearly every disc has the wrong root.

_Done when_ `namecheck.py` and `filings.py` find no more than before.

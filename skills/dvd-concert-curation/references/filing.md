# Filing and audits

There are two classes, music and spoken. An intro or outro is part of its work. Anything spoken that stands alone leaves the concert library and keeps its file name:

| File                             | Folder                        |
| -------------------------------- | ----------------------------- |
| A whole programme                | `<spoken>\Video\<person>\`      |
| A disc's bonus                   | `<spoken>\Extras\<person>\`     |
| An interview                     | `<spoken>\Interviews\<person>\` |
| A rehearsal film                 | `<spoken>\Rehearsals\`          |

## Flags

`flags` in a disc's `tags.json` is the only part written by hand. A changed `tags.json` makes an open plan void, so set flags before you plan or after you delete.

| `key`                                          | When                                              | `detail`                                         |
| ---------------------------------------------- | ------------------------------------------------- | ------------------------------------------------ |
| `nonMusicRelocated`                            | A spoken file was moved                           | Its new path below `<spoken>`, and the proof     |
| `nonMusicDupesRemoved`, `nonMusicOutputAbsent` | A copy was removed, or a title was never kept     | The path of the copy that stays, or the reason   |
| `lossAccepted`                                 | The user accepted that a title of the list is lost | `<title_file>; <who accepted it>`                |

## Audit

`filings.py` compares both libraries with every `tags.json`; its header lists what it finds. `namecheck.py --library <library>\Classical` checks the names. Both only read. For each finding, look at the file itself before you act:

- **A title filed under another name:** the file was renamed or moved. Add the flag for a move. After a rename, research writes the new name into `title_file`.
- **A title whose file is nowhere:** search both libraries, `Raw\` and staging by length before you ask the user about a loss.
- **`title differs from filename`:** the stored titles are a rip's own. Write them as [checks.md](checks.md#tools) says.
- **`repeats sibling files`:** the source of its neighbours. Prove and delete it with a manifest: [cut.md](cut.md).

## Rename or move what is filed

Show the user a list with the old and the new name of each folder and file, and act on their yes. Rename the folders, then the files, then run `sync-disc.py report`, and `apply` with a new journal, so that each `disc` field names its folder again. _Done when_ `namecheck.py` and `filings.py` find no more than before.

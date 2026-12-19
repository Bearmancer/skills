# Skill taxonomy

All skills in this repo, grouped by what they are for. Each skill sits in exactly one domain. The **Kind** column says what the skill does:

- **Reference**: facts or standards to consult
- **Workflow**: a multi-step job that ends in a finished result
- **Lookup**: finds data about one named thing
- **Transform**: rewrites existing content
- **Troubleshoot**: diagnoses a failure and fixes it
- **Tool**: generates or drives an artifact
- **Routing**: picks other skills or tools for a task
- **Process**: records, tidies or reconciles work

## Media libraries

| Skill                                                    | Kind      | Covers                                                                                            |
| -------------------------------------------------------- | --------- | ------------------------------------------------------------------------------------------------- |
| [arr-api-reference](../arr-api-reference/SKILL.md)       | Reference | Sonarr, Radarr, Prowlarr, SABnzbd, qBittorrent, Emby and Bazarr: HTTP APIs, on-disk paths, triage |
| [subtitle-triage](../subtitle-triage/SKILL.md)           | Workflow  | Subtitle provenance, sync and replacement in Arr libraries                                        |
| [embed-video-dl](../embed-video-dl/SKILL.md)             | Workflow  | Downloading video from embed-based sites when yt-dlp fails                                        |
| [dvd-concert-curation](../dvd-concert-curation/SKILL.md) | Workflow  | Turning ripped classical and concert DVDs into complete works                                     |

## Music

| Skill                                                    | Kind      | Covers                                                                 |
| -------------------------------------------------------- | --------- | ---------------------------------------------------------------------- |
| [audio-tagging](../audio-tagging/SKILL.md)               | Workflow  | Classical FLAC tagging and MusicBrainz/Discogs release lookup          |
| [music-lookup-artists](../music-lookup-artists/SKILL.md) | Lookup    | Recording dates, venues, credits, MBIDs, track lists and tags          |
| [file-tracker-request](../file-tracker-request/SKILL.md) | Workflow  | Posting, filling and editing Redacted (RED) and Orpheus (OPS) requests |
| [lyric-romanizer](../lyric-romanizer/SKILL.md)           | Transform | Romanizing and translating non-English lyrics into study sheets        |

## Research and lookup

| Skill                                                  | Kind      | Covers                                                                        |
| ------------------------------------------------------ | --------- | ----------------------------------------------------------------------------- |
| [catalog-search](../catalog-search/SKILL.md)           | Lookup    | Finding catalog works, series, studios and performers by style, tag or roster |
| [mcp-key-rotation](../mcp-key-rotation/SKILL.md)       | Tool      | API key rotation for the keyed web-data MCP servers                           |
| [web-mcp-routing](../web-mcp-routing/SKILL.md)         | Routing   | Choosing the web-data MCP server and tool for a job                           |
| [research-rigorously](../research-rigorously/SKILL.md) | Workflow  | Ledgered, verified research where every claim is sourced                      |
| [language](../language/SKILL.md)                       | Reference | Synonyms, etymology, word origins and literary attestation                    |

## Software development

| Skill                                                | Kind         | Covers                                                             |
| ---------------------------------------------------- | ------------ | ------------------------------------------------------------------ |
| [code-modernization](../code-modernization/SKILL.md) | Reference    | Writing and reviewing Kotlin and Python with current APIs          |
| [fast-tests](../fast-tests/SKILL.md)                 | Troubleshoot | Measuring and cutting slow or flaky test suites                    |
| [shell-gotchas](../shell-gotchas/SKILL.md)           | Troubleshoot | Shell commands that fail, hang or misquote on Windows              |
| [github-create](../github-create/SKILL.md)           | Workflow     | Issues and PRs on third-party GitHub repos, and triage of your own |
| [ps-wizard](../ps-wizard/SKILL.md)                   | Tool         | PowerShell wizards for steps only a human can take                 |

## Agent workflow and process

| Skill                                                      | Kind    | Covers                                                                                    |
| ---------------------------------------------------------- | ------- | ----------------------------------------------------------------------------------------- |
| [ledger](../ledger/SKILL.md)                               | Process | Recording non-trivial work in LEDGER.md so it survives compaction                         |
| [re-anchor](../re-anchor/SKILL.md)                         | Process | Consolidating handoffs, pruning branches and worktrees, reconciling trackers across repos |
| [omc-map](../omc-map/SKILL.md)                             | Routing | Choosing and chaining oh-my-claudecode skills                                             |
| [personal-mode-profile](../personal-mode-profile/SKILL.md) | Process | The owner's standing work profile: one topic per chat                                     |
| [decision-form](../decision-form/SKILL.md)                 | Tool    | Clickable tick-box decision pages saved as a secret gist                                  |

## Legal

| Skill                                                                | Kind     | Covers                                          |
| -------------------------------------------------------------------- | -------- | ----------------------------------------------- |
| [complaints-and-escalations](../complaints-and-escalations/SKILL.md) | Workflow | Indian complaint, refund and escalation letters |

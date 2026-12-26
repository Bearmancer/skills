# research-rigorously design record

The decisions in force, numbered. Each gives its why and points to the code that holds it. Read the entry before changing the code under it, and the [maintainer rules](#maintainer-rules) before any change to the skill. The values (limits, counts, windows) are in the code, not here.

**0001 Files are the run's only state, and the script calls no model.** Each step's brief and reply is a file under the topic's chapter folder. A chapter's next step is the first reply that is missing or wanting, so no progress record can disagree with the files, and a finished step is never redone. The agent and the helpers do every AI step, because the script can check a reply but cannot judge one. Why: a run killed midway resumes from its files alone. Code: [`run.py`](../scripts/run.py), [`workspace.py`](../scripts/workspace.py), [`replies.py`](../scripts/replies.py).

**0002 Three helpers per chapter, and no clock or cap.** A chapter runs a fresh researcher, a fresh second-looker and a fresh checker. The second-looker continues for its repair and the checker for its rereads. Each step has one pass and one repair. Helpers of different chapters run side by side and share only the plan. Why: the bound comes from the steps, so a run's helper count is known when the plan is approved, and a timer would only cut work the files already bound. Code: [`run.py`](../scripts/run.py) (`role_of`, `Chapter.evaluate`), [`cli.py`](../scripts/cli.py) (`_say`).

**0003 A bad reply gets one fix, and a second fault counts as a crash.** A reply that is malformed, not UTF-8 or incomplete goes back to the same helper once, with the list of what is missing. A helper that crashes, or is gone, is replaced by a fresh one that gets the same files. Its crash report names the step the helper was for, and a report for another step is refused, so no crash is counted. A second crash, or a second bad reply, in one step holds the chapter. Why: the list names the fault, so one fix usually suffices, and two faults in one step point to a problem the script cannot repair. Code: [`run.py`](../scripts/run.py) (`Chapter.reply`, `Chapter.crash`, `report_crash`, `CRASH_LIMIT`), [`replies.py`](../scripts/replies.py).

**0004 The owner decides a stuck chapter.** A chapter is stuck when research finds no facts, when one step's helper fails twice, or when it loses its title, its answer, a planned term or all its items. The owner retries it, drops the chapter, or drops a term. Dropping a chapter drops only the terms that no other chapter holds. Why: each of those losses changes what the page promises, and only the owner's plan can change that. Code: [`run.py`](../scripts/run.py) (`Stuck`, `retry`, `drop_chapter`, `drop_term`), [`gate.py`](../scripts/gate.py) (`losses`).

**0005 The script opens every page and matches each quote on whole words.** A quote counts only when the script's own read of the page holds it. Matching ignores case and punctuation, keeps digits whole and skips timestamps, so "art" does not match "start" and "1" does not match "10". Why: no copy of page text from a helper is trusted. Code: [`gate.py`](../scripts/gate.py) (`find_words`, `normalize_text`), [`fetch.py`](../scripts/fetch.py) (`Page.locate`).

**0006 A source's kind decides what settles a fact, and quotes alone set the verdict.** A primary kind settles a fact alone. Outlets and reference works need a second source from another publisher, with no known link to the first. Forums, blogs, social posts and unknown kinds settle nothing. Wikipedia, Reddit and Facebook prove nothing and serve only to find better sources. Two links are one source when `source_key` gives them the same key: one page address without tracking or time parameters, or one video. The script sets each verdict (true, untrue, disputed or not-found) from the quotes, so no helper's opinion decides one. Why: a verdict must rest on what the sources say, and the kinds and hosts are the owner's rules. Code: [`gate.py`](../scripts/gate.py) (`T1`, `T2`, `T3`, `LEAD_ONLY`, `verdict`, `source_key`).

**0007 A recording's length needs two independent sources.** For music rules, a timing claim needs two quotes from unrelated publishers. Why: a figure from one catalogue is checked by nothing else, and two independent figures check each other. Code: [`gate.py`](../scripts/gate.py) (`_length_needs_two`), [`music/rules.md`](domains/music/rules.md) (Timing).

**0008 The plan names the rule set, and bans come from the rule files.** No code guesses a rule set from the words of a request, so a question about classical AI loads no music rules. Streaming services and lead-only hosts are read from their rule files. A composer or era ban drops a recommend pick at the source check. A composer ban is hit by a pick's name, and by any name in a label, a box or an extra section. An era ban is hit by any sentence that names the era. A composer is unbanned only when the question names him. Why: the owner approves the plan, and each ban has one copy in its file. Code: [`domains.py`](../scripts/domains.py), [`gate.py`](../scripts/gate.py) (`EXCLUDED`, `banned_pick`, `_ban`), [`run.py`](../scripts/run.py) (`drop_banned`).

**0009 Briefs come from `roles.md`, and the agent never retypes them.** The script builds each brief from named sections of [`roles.md`](roles.md), adds the rule files the plan names and the job, and writes the brief to a file. Helpers reply to files, and the agent passes paths only. Why: a retyped brief or reply can drift from the file the script reads. Code: [`briefs.py`](../scripts/briefs.py), [`run.py`](../scripts/run.py) (`Chapter.reply`).

**0010 Every visible text is an item, and a verdict holds only for its exact text and evidence.** Each sentence, title, heading, table cell, date and label the script did not generate is an item with an id. A checker's verdict is stored with the item's text, its facts, its attribution, its box, and the evidence under each fact: that fact's verdict and the quotes that count for it. A verdict on any of these is void, and the checker judges the item again before it can be removed. A supported item copies at least three words from one of its quotes, or the whole quote when that is shorter, and the script checks that they are in it. In a fact-check the text of a claim is the owner's input: it needs no fact and is never removed. Why: a check of one wording or one body of evidence must not pass a changed one, and "supported" must be something a script can test. Code: [`gate.py`](../scripts/gate.py) (`Item`, `signature`, `_exact_text`, `_words_in_quote`, `MIN_COPIED`), [`run.py`](../scripts/run.py) (`Chapter.outdated`), [`chapter.py`](../scripts/chapter.py).

**0011 Disagreement goes in the boxes, and the boxes follow the verdicts.** A plain item names only true facts, a Debate item only disputed ones, and an Errata item only untrue ones. A fact-check has no Debate, Errata or extra box. Its items are explanations, held for each claim in the chapter's `explanations`, and each shows in the explanation box. An explanation is supported only by the quotes on the side of its fact's verdict: the supporting quotes of a true fact, the contradicting quotes of an untrue one, and both sides of any other. Why: a page must not present a settled point as contested, or a false belief as true, and an explanation must say what its sources say. Code: [`gate.py`](../scripts/gate.py) (`BOX_VERDICT`, `_box_verdict`, `stances`, `WON`), [`run.py`](../scripts/run.py) (`Chapter.shown`), [`chapter.py`](../scripts/chapter.py) (`build`).

**0012 A removal takes its dependents with it, and the neighbours are judged again.** After one repair, an item that fails is removed and listed. An item whose verdict is out of date is judged again before any removal of it. The checker rereads the neighbours of each removal and each item whose evidence changed, and a neighbour that fails goes too, until nothing needs a reread. A table cell removes its row, a diagram node removes its edges, a branch label removes its branch, and an emptied section goes. A claim whose explanation is removed keeps its verdict. Why: a removal changes what the items beside it say, and a table or diagram must stay whole. Code: [`run.py`](../scripts/run.py) (`settle`, `remove_failing`, `outdated`), [`chapter.py`](../scripts/chapter.py) (`prune`).

**0013 The approved plan binds the page.** The plan's chapters, titles, covers and terms decide what the page holds, and the gate rejects a page that lacks a planned chapter or term. Why: the owner approves the scope before any helper spends cost. Code: [`plan.py`](../scripts/plan.py), [`gate.py`](../scripts/gate.py) (`CHAPTER_RULES`, `PAGE_RULES`).

**0014 A chapter over about 600 words is published and named.** The plan splits a chapter expected to pass that length, except in recommend mode. Publishing names any chapter over it. Why: a long chapter is harder to check, so the owner sees each one named. Code: [`ship.py`](../scripts/ship.py) (`LONG_CHAPTER`).

**0015 The second-looker searches only for gaps.** The gaps are facts the research left unsettled, failed quotes, facts without a primary source, and disputes. With none of them, the second-looker does not search. Why: every new fact goes through the same checks, so a search without a target only adds work. Code: [`run.py`](../scripts/run.py) (`search_targets`).

**0016 Pages are read in order: the script's fetch, then Exa, then Tavily.** The script fetches a web page itself. When that page is refused, empty, not found or without the quote, the reader asks Exa, then Tavily. Each vendor is reached only through the `mcp-key-rotation` launcher. A route is tried once per source, and its failure stays in the source's record until a retry or a fresh read clears it. Why: one reader's refusal should not decide the page, and a failed route should not cost a second paid call. Code: [`fetch.py`](../scripts/fetch.py) (`Reader.read`, `VENDORS`, `_client`).

**0017 A rotated key is retried once, and a spent vendor is skipped.** The launcher's text says when a key was rotated or when all keys are spent. Why: a retry takes the new key, and a spent vendor cannot answer the rest of the run. Code: [`fetch.py`](../scripts/fetch.py) (`ROTATED`, `SPENT`, `Reader._vendor`).

**0018 PDFs go to the vendors, and PDFs on disk are refused.** A web PDF skips the script's own fetch and goes to Exa, then Tavily. Both return typed text only, so a quote they cannot find may sit in a scan, and the message says so. A PDF on the owner's disk is refused by name. Why: the vendors read web addresses only. Code: [`fetch.py`](../scripts/fetch.py) (`_direct`, `_file`, `PDF_ON_DISK`).

**0019 A video or audio file is read from its captions, or else from a machine transcript.** Captions come first, in the video's own language where the video names one. Without captions, yt-dlp fetches the audio and whisper-ctranslate2 writes the text on the owner's PC. The page says that its quotes come from a machine transcript. Why: a transcript is a machine's wording, and the reader must be told. Code: [`fetch.py`](../scripts/fetch.py) (`_video`, `_transcribe`, `_media`), [`render.py`](../scripts/render.py) (`_machine_note`).

**0020 Publishing rereads each cited page, and removes only what is proven gone.** A quote is gone when the page answers 404 or 410, when every route that found the quote at the first read has read the page again without it, or when its DOI is retracted. A page whose saved digest or duration matches is not read again. A failed read proves nothing, so publishing waits. When a quote is gone, it is marked lost, and the checker rereads the items whose evidence changed before publishing reads the sources again. Why: a page that is down or blocked is no evidence that the quote left it. Code: [`ship.py`](../scripts/ship.py) (`_recheck`, `_unchanged`, `_gate`), [`run.py`](../scripts/run.py) (`Chapter.lose`), [`publish.py`](../scripts/publish.py).

**0021 Publishing waits when it cannot decide, and the owner may drop a source.** Publishing removes nothing it cannot prove gone. It names the page and the reason, and exits 3. The owner may drop a source with `rr publish --drop-source <url>`, which marks every quote from that source lost, so the checker rereads its items and publishing reads the sources again. A URL that no cited quote comes from is refused. A link that a plain fetch did not answer is named, and publishing does not wait for it. Why: when the script cannot decide, the owner decides what the page loses. Code: [`ship.py`](../scripts/ship.py) (`_gate`, `_read_again`), [`cli.py`](../scripts/cli.py) (`cmd_publish`).

**0022 Crossref settles retraction and nothing else.** DOIs come from the cited link and the page's own metadata. A retraction entry removes the items that rest on that source. A DOI that Crossref does not hold is reported as not covered. A Crossref failure makes publishing wait. Why: a retraction is the one fact a catalogue settles, and a missing record is a gap in the catalogue, not a failed claim. Code: [`fetch.py`](../scripts/fetch.py) (`retraction`, `dois_in`, `meta_dois`), [`ship.py`](../scripts/ship.py) (`_read_again`).

**0023 Publishing commits to master, and a live test decides it.** Publishing targets master of the site clone. It refuses a topic that `site.reserved` refuses: a name the site keeps for itself, or a folder that holds files and is not a course. It also refuses a clone that is not on master, that has a revert, merge or cherry-pick in progress, that holds uncommitted, untracked or ignored files at a path it writes or deletes, or that holds commits which are not on origin and are not its own, since pushing would send them. Each file it writes is journalled first. At the next run a kill is undone: each file that holds what was written is restored, and a commit made and not pushed is dropped. A commit a kill left is pushed if need be and goes on at the live test. The commit names only the run's own paths. The live test polls until each page's bytes match, each deleted page answers 404, and the home index lists each page written and none deleted; a mismatch reverts the commit. After a live pass the run's saved files are deleted. Publishing and removal of one topic share a lock. Why: a live page is verified rather than assumed, and unrelated work in the clone is never pushed or changed. Code: [`publish.py`](../scripts/publish.py) (`GitPublisher`, `GitPublisher._recover`, `live_check_until`, `topic_lock`), [`ship.py`](../scripts/ship.py) (`_live`, `clear_state`), [`site.py`](../scripts/site.py) (`reserved`).

**0024 Fact-check pages are unlisted, and nothing private reaches a page.** The owner's own input shows as a hash, and a local file as withheld. A source's publisher is its link's host, or one of those two labels, never a helper's words. A source that failed shows one of four fixed reasons: retracted, gone, the quote not found, or the page not read. An item's text holds no web address or file path. No local path or raw tool error reaches a page. Why: the owner's text stays the owner's, and a tool's own error can hold a path or a name. Code: [`ship.py`](../scripts/ship.py) (`_shown_url`, `_publisher_of`, `_docs`), [`run.py`](../scripts/run.py) (`RETRACTED`, `GONE`, `ABSENT`, `UNREAD`), [`gate.py`](../scripts/gate.py) (`ADDRESS`, `_no_address`), [`render.py`](../scripts/render.py) (`noindex`).

**0025 Each mode has its layouts, and learn makes one page per chapter.** The layouts each mode allows are in [`chapter.py`](../scripts/chapter.py), and [`layouts.md`](layouts.md) describes them. The other modes place their chapters in one page, in plan order. A topic has one published form: a publish replaces every page of the topic, whatever mode published it. Why: a course needs a page for each lesson, an answer reads best as one page, and a page of another form would otherwise stay live beside the new one. Code: [`ship.py`](../scripts/ship.py) (`_render`, `_replaced`), [`site.py`](../scripts/site.py), [`remove.py`](../scripts/remove.py) (`resolve_footprint`).

**0026 Topic removal deletes the topic and checks that it is gone.** `rr remove` deletes the topic's published files and its run state, regenerates the home index, and checks that each removed path answers 404 and that the home index lists none of them. Inbound links to the topic block removal unless `--force` is given. Removal refuses a reserved topic name, as publishing does (0023). Why: a removed page must not stay reachable, and a link to it would break without notice. Code: [`remove.py`](../scripts/remove.py) (`_remove`, `resolve_footprint`), [`publish.py`](../scripts/publish.py) (`topic_lock`).

**0027 The skill holds no key.** Keys and their storage belong to `mcp-key-rotation`. This skill's code reads only the launcher's outcome text, and `rr exa` gets its key from the environment the launcher starts. Why: one owner holds the key state. Code: [`fetch.py`](../scripts/fetch.py), [`exa.py`](../scripts/exa.py).

**0028 `rr exa` makes the Exa calls that the MCP server does not make.** The calls are answer, batch and agent stop or cancel. The key goes only in the request header and never appears in output. Why: the MCP server lacks these calls, and the key stays with the launcher. Code: [`exa.py`](../scripts/exa.py).

**0029 The URL audit stands apart from publishing.** `rr urlaudit` classifies each URL as `OK`, `BROKEN`, `JS?` or `BLOCKED`. Publishing does not run it, because publishing reads its own cited pages. The audit covers every URL the agent emits, including those in issues and pull requests, which have no page for publishing to read. Code: [`urlaudit.py`](../scripts/urlaudit.py).

**0030 Selfcheck is the check bar, and it runs offline.** `rr selfcheck` runs every check with fake readers and publishers, with no credential, network, real state root or real site. CI runs it on changes to the skill. Why: a check that needs the network or a key cannot run on every change. Code: [`selfcheck.py`](../scripts/selfcheck.py), [`checks.yml`](../../../.github/workflows/checks.yml).

**0031 The live test is manual, and it spends paid reads.** `rr live-test` reads a refused page, a PDF and a video without captions for real. CI and the selfcheck never run it. Why: it needs the network and spends the owner's read credits. Code: [`live_test.py`](../scripts/live_test.py).

**0032 The script needs only the standard library, plus two programs for video and audio.** A video or audio read needs `yt-dlp` on the PATH, and a file without captions also needs `whisper-ctranslate2`, installed with `uv tool` on Python 3.13. A missing program stops the run and is named. Why: the script has nothing to install, and no run fails in silence. Code: [`rr.py`](../rr.py), [`fetch.py`](../scripts/fetch.py) (`program`).

**0033 Sources are lawful, and BoardGameGeek is read through its public pages and XML API only.** Why: the owner's rule, and the site's terms, which forbid a login. Code: [`roles.md`](roles.md) (Looking things up).

**0034 The reader profile sets the scope: global, with India included.** The second-looker's brief carries the profile. The reader is in India, so the default scope is global and India is one included lens. Prices appear only when the topic involves cost, in INR, with the original currency beside it when the source differs. Why: the reader's own context, without making India the frame. Code: [`roles.md`](roles.md) (Reader profile), [`briefs.py`](../scripts/briefs.py) (`_extras`).

**0035 Rules mode ranks its sources.** The brief ranks them: the publisher's rulebook, then its rules or product page, then its FAQ, then official errata, then designer or publisher forum posts. Player forum posts count as the forum kind and settle nothing. Why: the rulebook is the authority, and the order keeps lower sources from overriding it. Code: [`roles.md`](roles.md) (Rules mode), [`briefs.py`](../scripts/briefs.py) (`_extras`).

## Maintainer rules

Read these before any change to the skill. A "Why" names the failure that the rule prevents.

Checks:

- Run `rr selfcheck` before any commit that touches the skill (0030).
- Each gate rule sits in one of the rule dicts in [`gate.py`](../scripts/gate.py). The selfcheck takes each rule out in turn and checks that its bad sample then passes, so a rule with no bad sample fails the check. Why: a rule nobody tests can be deleted without a sign.
- `rr --help` and `rr <command> --help` write nothing. Why: a help call that wrote state could start a run.

Commands and imports:

- Every command or flag named in [`SKILL.md`](../SKILL.md), a docstring or a message exists in `rr <command> --help`. On a rename, search the docs and messages for the name being replaced in the same change. Why: a doc that names a missing flag sends the agent into an error.
- Modules under [`scripts/`](../scripts/) import as the `scripts` package, and use the standard library only ([`rr.py`](../rr.py)).

Prompt text:

- [`roles.md`](roles.md), the rule files under [`domains/`](domains/) and [`layouts.md`](layouts.md) are prompt text, and the code reads them. [`briefs.py`](../scripts/briefs.py) takes the `##` sections of `roles.md` by name. [`domains.py`](../scripts/domains.py) splits the classical exclusions at `## Composer ban list`, and reads the `- Domains,` line of `music/rules.md`. [`gate.py`](../scripts/gate.py) reads the `- Proof bans` line of `general/exclusions.md`. Keep those names and lines, or change the code with them. Why: a renamed heading or line silently drops a brief section or a ban.
- A rule that applies to every music rule set goes in [`domains/music/rules.md`](domains/music/rules.md). Why: a domain file that carries its own copy drifts from the others.
- A new helper step needs a section in `roles.md`, a reply check in [`replies.py`](../scripts/replies.py) and a step in [`run.py`](../scripts/run.py). Why: the brief, the reply check and the run each read the step by name.

State and paths:

- Run state lives under the state root, and [`workspace.py`](../scripts/workspace.py) (`Layout`) owns every path. Why: one module decides every path, so a path cannot be built from raw text.
- A topic goes through `workspace.topic_slug` before it becomes a path or a URL. Why: a topic names directories and page addresses.
- Only publish and remove write into the site clone. Why: the clone is the live site's source, and every other step works in the run's own folder.

## Module map

The modules behind `rr`. `rr --help` lists the commands.

- [`rr.py`](../rr.py): the entry point, which runs `scripts.cli`.
- [`cli.py`](../scripts/cli.py): the commands, their exit codes and the step messages.
- [`plan.py`](../scripts/plan.py): checks a plan.
- [`run.py`](../scripts/run.py): a chapter's steps, its reply files, and the stuck, retry and drop actions.
- [`briefs.py`](../scripts/briefs.py): builds each brief from `roles.md`, the rule files and the job.
- [`replies.py`](../scripts/replies.py): checks each helper reply, and names what is missing.
- [`chapter.py`](../scripts/chapter.py): the layouts per mode, the items, the chapter tree and its removals.
- [`gate.py`](../scripts/gate.py): the source rule, the item rules, the chapter rules and the publish page rules.
- [`fetch.py`](../scripts/fetch.py): reads sources through the script's fetch, Exa, Tavily, video, audio and files, and checks DOIs against Crossref.
- [`mcp.py`](../scripts/mcp.py): a stdio client for the launcher's vendor servers.
- [`domains.py`](../scripts/domains.py): the rule files and the bans they hold.
- [`ship.py`](../scripts/ship.py): publishing, which runs the gate, renders the pages, commits and tests them live.
- [`publish.py`](../scripts/publish.py): the git commit, push and revert, the journal that a kill is undone from, and the live check.
- [`remove.py`](../scripts/remove.py): topic removal.
- [`site.py`](../scripts/site.py) and [`render.py`](../scripts/render.py): the pages and the home index in the site clone. [`footnotes.py`](../scripts/footnotes.py): footnote markup.
- [`workspace.py`](../scripts/workspace.py): the state root, the paths, the topic slugs and the JSON writes.
- [`locks.py`](../scripts/locks.py): the file lock for `publish.lock` and for each topic's lock.
- [`urlaudit.py`](../scripts/urlaudit.py), [`exa.py`](../scripts/exa.py), [`live_test.py`](../scripts/live_test.py), [`selfcheck.py`](../scripts/selfcheck.py): `rr urlaudit`, `rr exa`, `rr live-test` and `rr selfcheck`.
- `assets/`: the theme files, which the site clone takes when it has none of its own.

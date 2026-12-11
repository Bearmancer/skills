# Doc audit

A read-only cleanup audit of one repo's docs and the tracker docs linked to it, as one pool. Local and tracker docs are equal members: neither is the reference. It finds sprawl, duplicates, drift between copies, stale content, contradictions, and docs in the wrong place, on either side. Each fact ends with exactly one home, chosen by `placement.md`; every other copy is merged into it and deleted, wherever it sits. Done for a repo means no cross-side pair and no mirror remains. It writes nothing. Phase 4 of `SKILL.md` applies its findings only after they are verified and the user approves them. Run it one repo per round. Why: rounds stay small enough to compare.

Every file this audit writes goes under `$R = $OMC/re-anchor/audit/<repo>/`, never the session scratchpad. Why: the scratchpad can be cleared mid-run, and a lost findings file costs a full rerun.

## Steps

1. **Inventory, no model reading.** Set `PROJECT` in `trackers/<tracker>-inventory.js` to the repo's top-level Project, paste the script whole into one `execute_code` call, and save its logged lines with one Write to `$R/tracker-inventory.txt`. Done when: a `SUMMARY` line is present. Why: the script reads only the docs linked to this repo, and its lines are kept short so saving them is cheap.
2. **Pool, no model reading.** Run `uv run $SKILL/scripts/doc_corpus.py --repo <repo> --tracker-inventory $R/tracker-inventory.txt --out $R/corpus.json`. It lists every markdown file in the repo and the linked tracker docs, pairs near-duplicates across both sides, and sets each mirror's `mirror_state`: `missing`, `not-a-file` (a folder, branch or export), `drift-suspect` (size differs by more than a quarter) or `same-size`. Done when: exit 0.
3. **Read.** Spawn one haiku reader per batch in `corpus.json`, all in one message, with the § Reader brief. Each reader writes `$R/digests/batch-<n>.json`. Then run `uv run $SKILL/scripts/doc_corpus.py --check-digests $R/digests --corpus $R/corpus.json`. Done when: exit 0. It compares the last 20 letters and digits of each tail, so a tool's formatting does not count as a miss. On a miss, rerun that doc alone once. Why: an agent cannot count characters, but it can quote the last words, which it only has if it read to the end.
4. **Judge.** Spawn one sonnet judge with the digest folder, `corpus.json` and `placement.md`, using the § Judge brief. It writes `$R/findings.json`. Done when: every finding has a category, its docs, a quote from each doc it names, and an action.
5. **Verify.** Spawn haiku verifiers, one per 10 findings, all in one message. Each re-reads the docs a finding cites and marks it `correct` or `wrong` with one evidence line, writing `$R/verified-<n>.json`. Done when: every finding is marked. Precision is correct divided by findings. Only `correct` findings go to phase 4. Why: an unverified judge was right on 3 of 8 findings.
6. **Record.** Append one row to `$SKILL/references/doc-audit.tsv` with these columns: `repo`, `budget`, `docs`, `chars`, `batches`, `coverage`, `agents`, `tokens` (all agents together), `seconds`, `findings`, `precision`, and `tokens_per_100k`. Done when: the row is written. Why: the same columns across rounds show whether a change helped.

## Routing

`doc_corpus.py` packs docs into batches, largest first, counting each doc as its characters plus a fixed per-doc cost, with at most 8 docs per batch. A doc longer than `BUDGET` is split into parts. Each part goes to its own reader, which reads the doc in full but digests only the line range its part names. Why: per-doc overhead, not characters, made a 17-doc batch cost more than a 70000-character single doc.

## Reader brief

Model: haiku, `effort: xhigh`.

> Read each doc below in full: local files with Read, tracker docs with `read_document` and their secret. Do not skim. Use only Read, `read_document` and Write: no other tools, no advisor, no agents. For each doc, build one JSON object: `{"key", "tail", "purpose", "topics", "claims", "refs", "doc_type_fit"}`.
>
> - `tail`: the last 60 characters of the doc, copied as the tool showed them.
> - `purpose`: one line, what the doc is for.
> - `topics`: up to 6 keywords.
> - `claims`: up to 15 checkable statements, each `{"text", "type": "rule|decision|status|todo|fact"}`. Prefer the statements another doc might repeat or contradict.
> - `refs`: the files, repos, branches, issues and other docs it names, exactly as written.
> - `doc_type_fit`: whether the content matches its `type`, and if not, which type it reads as.
>
> Write the list to `<digest path>`. Your final reply is that path and your progress; send no messages.
>
> Docs: `<key, path or secret, name, type, part if any>`

## Judge brief

Model: sonnet.

> You are cleaning up one repo's docs and its tracker docs as one pool. Neither side is the reference. Read the digests in `<digest folder>`, the pairs and `mirror_state` flags in `<corpus.json>`, and the placement table. Use only Read and Write. Report findings in these categories:
>
> - `duplicate`: two or more docs carry the same content or purpose, including every tracker doc that mirrors a file. The placement table picks the one home; the finding deletes or empties every other copy.
> - `sprawl`: one topic is spread across several docs that should be one.
> - `contradiction`: two docs, or a doc and a repo fact, state opposite things.
> - `stale`: a doc states as current something done, removed or superseded elsewhere.
> - `drift`: a mirror no longer matches its source (`mirror_state` plus content evidence).
> - `wrong-location`: a doc on the wrong side, or in the wrong space, type, parent or folder, by the placement table.
> - `dated`: a dated name or historical wording, where the content should state only the current decision.
>
> Each finding is `{"category", "docs": [key], "evidence": [{"doc", "quote"}], "action": "merge-into|delete|move-to|retype|rewrite", "target"}`. Each quote is at most 20 words, copied from the digest. A finding about two or more docs quotes each of them. Report only what the quotes prove; leave out anything you would mark low confidence. Write the list, sorted by category, to `<findings path>`. Your final reply is that path and your progress; send no messages.

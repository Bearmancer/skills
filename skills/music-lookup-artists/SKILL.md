---
name: music-lookup-artists
description: "Look up a recording or release: dates, venue, credits, MBID or Discogs match, track list, cover art, tags.json research, or a bare MusicBrainz or Discogs link. Not for writing tags (audio-tagging)."
---

# music-lookup-artists

The single home for music metadata: where to look, in what order, when to stop, what is banned, how every search delegation is briefed. Pick the branch, read only its files, stop at its done line.

The decisive rule: **a lookup ends at the first source that answers it** (`references/routing.md`, Stop rule). A booklet-derived page giving the date and venue is the answer; do not go on to MusicBrainz.

## Environment contract

- **One credential, for one call.** The only credential is the `DISCOGS_TOKEN` environment variable, read for `GET api.discogs.com/releases/<id>` to get a box's `notes` field (`references/sites.md`, Discogs). Send it in the Authorization header only; never write it to a file, log, URL, citation or briefing. No scraping API key, local secret files or shell assumed. MusicBrainz is an open API (fixed User-Agent `music-lookup-artists/1.0`, never a personal address). Discogs and AllMusic are read as public web pages through the search MCPs.
- **Tools — Firecrawl last:** start with the built-in web search and fetch, then the other connected MCPs (**Exa**, **Tavily**, ZenRows), and **Firecrawl** only after those have failed, in the order `references/mcp-playbook.md` sets (the `web-mcp-routing` ladder). Tool mechanics (billing, caps, returns) come from the `web-mcp-routing` skill; owner order, music-site notes and the decision ladder are in `references/mcp-playbook.md`, which wins where they differ.
- **Host note:** in Claude Chat, Firecrawl is the hosted connector; no other environment difference matters.
- **Every search excludes the streaming domains and the banned label sites** (`references/exclusions.md`). A result on a banned site is discarded unread.

## The failure ledger (mandatory on every MCP delegation)

Keep a running list of every source that failed this lookup, with route and reason. **Every call to Exa, Tavily or Firecrawl carries the whole list plus the new sites to try** (template and worked example: `references/mcp-playbook.md`; measured seeds: `references/failures.md`). Never re-delegate a failed route; a blocked or empty source moves to the next rank and joins the ledger.

## Branches

1. **Answer a fact** (recording date and venue, label, catalogue, edition, track list).
   Read `references/routing.md` and `references/exclusions.md`. Open `references/sites.md` only for the site you are about to query.
   _Done when:_ the row's stop condition holds and the answer carries its citation, or the field is reported as not found with the sources tried.

2. **Cast sheet** (Composers / Orchestras / Soloists).
   Build it from the source's credits per `references/extract.md` (Cast sheet). In Claude Code write `%USERPROFILE%\Desktop\md-library\<site>\<slug>.md` (`<site>` = literal `musicbrainz`, `discogs` or `allmusic`; `<slug>` = release title lowercased, non-alphanumerics to `-`, cut at 60 chars); in chat, output the same sheet in the reply.
   Three headings, one bare name per line, alphabetized and deduplicated; the heading is the source's release title verbatim, errors included; never a role after a name (`Byron Janis piano` is wrong); an empty group reads `(none found)`.
   Review against the release page (leak directions in `references/sites.md`). Never hand-edit the sheet (owner rule): fix the extraction and regenerate from the source. Sources disagree by design: Discogs under-credits, AllMusic omits composers, MusicBrainz carries the booklet data.
   _Done when:_ every name traces to a credit line, every performer credit is either listed or consciously dropped, and a second source is reconciled.

3. **Tracker extract** (artist rows and the per-disc work list for `file-tracker-request`).
   Build the JSON exactly per `references/extract.md`. Roles: 1 Main, 4 Composer, 5 Conductor. MusicBrainz first; when it has no row, Discogs. Check `dual_credit_review` and `conductor_review`, and cross-check composers against retailer contents. In Claude Code write `extract.json`; in chat, output the JSON block.
   _Done when:_ the JSON matches the schema and every review list is resolved.

4. **Tag FLAC** (classical library) — **Claude Code only** (needs a shell and the local Toolbox exe). Follow the `audio-tagging` skill (it owns the tagging rulings): dry run, owner gate, apply, `audio verify`. In Claude Chat, stop at the lookup and hand the tag plan to the owner.
   _Done when:_ the tags on disk match the approved plan.

5. **DVD tags.json research.** Follow `references/dvd-tags-json.md`. Merging and naming stay in `dvd-concert-curation`.
   _Done when:_ every chapter has a value with confidence and evidence, or a flag for the owner.

## Files

- `references/routing.md`: the matrix (need, ranked sources, stop rule), the failure-ledger rule, discovery and fetch routes.
- `references/exclusions.md`: the streaming ban, banned label sites, banned hosts.
- `references/failures.md`: measured dead routes (the ledger seed).
- `references/sites.md`: per-site facts, page patterns and traps; the `toolbox audio lookup` recipes; the bulk-query rule.
- `references/mcp-playbook.md`: owner route order and tally gate, music-site notes for Exa, Tavily and Firecrawl, decision ladder, music briefing fields and worked example. Generic tool routing, ledger rules, briefing skeleton: the `web-mcp-routing` skill.
- `references/extract.md`: tracker-extract JSON schema, artist classification, work grouping, cast-sheet rules.
- `references/dvd-tags-json.md`: tags.json schema, join rule, research method.
- `scripts/mb_release.py`: release-level facts for a lucene query, one CSV row per recording. It needs `uv pip install musicbrainzngs` once. It sets its own User-Agent (`music-lookup-artists`) and paces requests: keep both. Other MusicBrainz lookups go through `toolbox audio lookup`.

Keeping this folder single-homed:

- Banned domains are listed only in `references/exclusions.md`; briefings and searches cite that file, never copy the list.
- The tagging procedure and tagging rulings live in the `audio-tagging` skill; this folder has no tagging file, so add none.
- Add no credential beyond `DISCOGS_TOKEN` to any reference or script.
- The decision ladder has one copy, in `references/mcp-playbook.md` (`routing.md` points to it). Generic MCP routing lives in `web-mcp-routing`: keep here only music-site facts and owner rulings, and never copy tool limits or generic gotchas back in. Owner route-order rulings go in the "Owner order" section of `references/mcp-playbook.md`.
- `file-tracker-request` consumes the schema in `references/extract.md` and links into `routing.md`, `exclusions.md`, `sites.md` and `mcp-playbook.md`: change the schema or rename those files only together with `../file-tracker-request/`.

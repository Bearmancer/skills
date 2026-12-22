# Music rules: every music domain

## Streaming ban

Music streaming services are banned on every music task: never a source, mention, fetch, citation, quote or link.

- Full ban (services, label sites, discard rule, YouTube exception): skill `music-lookup-artists`, file `references/exclusions.md`, the single home.
- Domains, pass as `excludeDomains` (or tool equivalent) on every search: `spotify.com`, `music.apple.com`, `classical.music.apple.com`, `music.amazon.*`, `music.youtube.com`, `tidal.com`, `deezer.com`, `qobuz.com`, `idagio.com`, `naxosmusiclibrary.com`, `ml.naxos.jp`, `soundcloud.com`, `pandora.com`. (Copy of the exclusions.md domain list, kept because scripts/domains.py parses this line: update both together.)
- Result lands on one anyway: discard unread.
- Output names a recording by conductor / orchestra / label only (the `Recording:` line). No listen pointers, no "available on X", no streaming track totals. Fact whose only witness is streaming: `[unverified — dropped]`.
- YouTube (`youtube.com`, `youtu.be`) outside ban: listen pointer only, never fact or timing source.

## Discography: entry -> trace -> verify

"Every recording of X" / "duration of Y" = research task.

1. Entry: sources, their order, stop rule, banned label sites and fetch routes: skill `music-lookup-artists`, files `references/routing.md` and `references/exclusions.md`. Query 2+ angles: work + performer; performer + label; catalog number; work title filtered by era/orchestra.
2. Trace each candidate to original session (venue, dates, orchestra), not sleeve date. Repress of known session: say so ("all other listings repress [session]").
3. Verify: state date/catalog/session conflicts in one line. "N recordings exist" only after N distinct sessions traced. State depth reached (one query / one source / full sweep).

## Timing: every duration

1. Publisher-stated duration (if any) + two independent label track totals (Naxos / CPO / Chandos / Hyperion / BIS / Discogs / Presto). Give movement breakdown with its sum. Example: Glass 5 CPO 35:20 = 10:28 + 6:42 + 5:50 + 12:20.
2. Movement sum contradicts stated total: say so. Never copy album total covering two works (Naxos 68:26 = Glass 5+6).
3. Known cuts: flag complete vs cut, never one number ("74:13 complete Maksymiuk – 63:39 cut Boguszewski/DUX").
4. Recordings differ beyond tempo variance: named range ("35:36 Raiskin – 41:37 Todorov"). Never memory number.
5. Instrumentation exactly per publisher score/parts. No chorus, organ, soloists publisher/label omit.
6. Disambiguate namesakes every time: Louis Glass (1864-1936) is not Philip Glass (1937-).
7. Forum posts (TalkClassical, Reddit) = leads only; back every forum number with publisher or label citation.
8. Length-bounded request (e.g. 45-60 min): drop works whose verified maximum < minimum (Glass 5 max 41:37, out of 45+).
9. No finale/chorus claim without movement-track evidence. Unverifiable: `[unverified — dropped]`, omitted from length-filtered answers.

## Reviews: checkable versus opinion

- Checkable against a second source: credits with role, work, composer, year, label, catalogue number, movement durations. A release year is not a recording date.
- Opinion, never a fact: interpretation, tempo, balance, sound, star ratings. Quote an opinion with its source.

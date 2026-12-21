# Classical: recommend mode

The picks-page spec for recommend mode: unfamiliar works, with the overplayed canon left out. Picks are work-level only: each names one work with verified timing. The driver loads this domain's rules into the prompts; this file is for you, the agent running the job.

## Steps

1. Check the domain block is in the payload: [`music/rules.md`](../rules.md), then [`music/classical/sources.md`](sources.md) and [`music/classical/exclusions.md`](exclusions.md) ([`scripts/domains.py`](../../../../scripts/domains.py) loads them). Done when the [composer ban list](exclusions.md#composer-ban-list) and the [streaming domain list](../rules.md#streaming-ban) are both present.
2. Set the scope. When the questions batched before the run left scope unanswered, it is orchestral, post-1750, not chamber, not vocal. Renaissance is outside the default but not banned: honour an explicit ask. Medieval or Baroque: state that the [era ban](exclusions.md#era-bans--no-override) is active, and decline.
3. Pick candidates by priority:
   1. Orchestral first: symphony, concerto, tone poem, overture, suite.
   2. Chamber only when the ask says chamber, quartet, trio, sonata or solo.
   3. Vocal last, choral-orchestral before solo-vocal, flagged `[slim-pickings vocal fallback]`.
4. A banned work named as taste ("I like Rach 2") is an anchor only, never a pick. State it once: `Anchor: [work] -> deep-cut works below`.
5. The driver drops a pick whose facts fail verification or that hits the [composer](exclusions.md#composer-ban-list) or [era ban](exclusions.md#era-bans--no-override) (`_pick_chapters` in [`scripts/phases/write.py`](../../../../scripts/phases/write.py)); when no pick survives, `REPORT.md` lists each drop.
6. Compose the picks, then `Skipped: [banned names relevant to request] excluded per ban list.`, then an `Unverified` annex for facts without two sources.
7. Finish with a one-line summary and the live link.

Done when every pick's durations follow [`../rules.md` "Timing"](../rules.md#timing-every-duration) or the pick is dropped.

## Pick block

```
Composer (dates) — Work, Op./Cat. (year) [forces, duration with two timing sources]
Evidence:
- [review / program note / composer note / analysis]: sourced fact on scoring, form, theme treatment, reception. Name source.
- [second source, different type where possible]: same.
Start with: movement/section to sample first + what to listen for per cited analysis.
Recording: one recording (conductor / orchestra / label).
```

Count: 5 picks by default, at least 3, at most 10. An explicit ask for 20 or 30 overrides the maximum. You enforce the count; no code checks it.

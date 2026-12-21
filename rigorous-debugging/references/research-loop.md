# Research loop

Depth for [SKILL.md](../SKILL.md) step 6: the working record, the reframe, the counters and the rebuttal. The round itself, the exits and the budget live in step 6.

## Working record

One row per hypothesis, kept in the [investigation log](setup-and-evidence.md#investigation-log). Write the rows before probing them; a list written after probing is a story about what you already saw. Three to five live rows per round, ranked:

| # | Hypothesis (axis) | Prediction: changing Y makes the bug go away | Distinguishing evidence (value, file:line, log, command) | Probe and its undo | Status |
| - | ----------------- | -------------------------------------------- | -------------------------------------------------------- | ------------------ | ------ |

Status is one of `open`, `eliminated: <evidence>`, `non-contributing: <evidence>`, `confirmed`. A row changes status only with the evidence beside it.

Spread rows across axes: user-code logic, library behaviour, environment state (process, port, file, lock, permission, disk, clock), config, versions and upgrades, async and timing, shared state, an observability gap (the error is raised but swallowed), build-versus-runtime (the code you read is not the code that runs), upstream defect (a known bug in the dependency or product), and binary level. Two rows with identical distinguishing evidence are one; find a real alternative. Where each axis's hypotheses come from: [hypothesis-sources.md](hypothesis-sources.md). How to rank and down-rank rows: [disconfirmation](setup-and-evidence.md#disconfirmation).

Before each probe, read the log: a probe whose outcome is already recorded is not run again, and a settled elimination is reopened only by new evidence.

## When a round yields nothing new: reframe

Reframe inside the loop when the [counters](#counters) say so. A single analysis inherits the framing of whoever asked, blind spots included. Three deliberately orthogonal framings force the analyses apart; where they agree is the signal. Give each the bug description and **all evidence so far, verbatim, with file:line references**.

**A. Obvious but missed.** What would a senior engineer spot in 30 seconds? Typos, off-by-one, wrong variable, constant or import; a stale cache or build; the wrong file edited, the wrong process or instance inspected; the test harness running different code than the app; editing `src/` while `dist/` runs. Three candidates ranked, one sentence each on why the evidence fits.

**B. System boundary.** What if the bug is not in the code being read but at a seam? A third-party SDK that contradicts its docs; middleware that mutates a request or response; a proxy or gateway that rewrites headers or bodies; build-time versus runtime env resolution; module load order; a shared-library or ABI mismatch; the wrong transport (HTTP/1.1 versus 2, TLS negotiation); a dependency or host that changed under you. Three candidates, each naming the boundary and the contract assumption that may be violated.

**C. Violated invariant.** Which assumptions held as true might be false? List the five most load-bearing assumptions behind the current rows; for each, the smallest runtime query that would falsify it and the observable expected if it holds versus fails. At least one query should be decisive.

Run them in parallel with one agent each where the user or project allows subagents (pin a model per worker per the user's usage rules, and tell each not to edit code or run git); otherwise run them yourself in sequence, writing each out in full before starting the next. If an `advisor` tool is available, consult it first with the log evidence in view.

**Synthesis.** Do not pick the top candidate of one framing; that throws away the point of three.

1. Agreement: candidates in two or more framings are strong signal and usually the bug.
2. Disagreement: a conflict between framings is uncertainty that runtime evidence, not more reasoning, must settle; each conflict becomes a distinguishing probe.
3. Take framing C's decisive queries verbatim into the next round.
4. New row set of at least three, drawn from the agreements and the disagreements.
5. Record the reframe and its number in the log, reset the failed-round counter, and return to step 1 of the round. The budget in [SKILL.md](../SKILL.md) step 6 is never reset, and an investigation gets at most two reframes.

If the second reframe still yields no hypothesis that is both new and falsifiable by an allowed probe, that is exit (b) in [SKILL.md](../SKILL.md) step 6.

## Counters

Keep a **failed-round counter** in the log: a round fails when it ends without a confirmed or eliminated hypothesis, or when every hypothesis is eliminated and no new lead appears. Keep a separate count of **fixes attempted**: a fix proven on a copy that did not remove the bug counts, even if its hypothesis looked confirmed. Keep a **budget count** of rounds and tool calls from the first round, against the budget in [SKILL.md](../SKILL.md) step 6.

| Situation                                                                                   | Action                                                                                       |
| ------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| One failed round, new distinguishing evidence in hand                                       | One more round with a refined set                                                            |
| Two consecutive failed rounds, or variations of one hypothesis                              | Reframe now                                                                                  |
| About two hours on the same bug, whatever the count                                         | Reframe now                                                                                  |
| Exit (b) in [SKILL.md](../SKILL.md) step 6 holds                                                         | Exhaustion: the not-fixed report in step 10                                                  |
| Three fixes attempted and failed, each exposing a new problem                               | Stop fixing; the pattern points at the design. Offer the architectural alternative in step 9 |

Three failed fixes with each revealing new shared state, coupling or breakage elsewhere signal a wrong design, not a wrong hypothesis. Stop at the third; carry the finding into the fix offer as an option (a refactor versus continued symptom repair).

## Rebuttal before closing

Before declaring a leader confirmed, let the strongest remaining alternative present its best case against it: the evidence it predicts that the leader does not explain, or a prediction the leader made that failed. The leader must answer with evidence, not assertion; if the rebuttal weakens it, re-rank. Two "different" hypotheses that reduce to one mechanism merge, and you say so; two that sound alike but imply different next probes stay separate.

## Exit

The two exits, the budget and the report shapes live in [SKILL.md](../SKILL.md) step 6 and step 10. Two terms they use:

### Non-contributing

An alternative is non-contributing when it is real but removing it does not change the symptom; show that with a toggle, not an opinion. Two causes that both contribute are both part of the root cause: say so, and fix both or name the one left.

### Unblocker

Name one unblocker, the cheapest, not a menu. It is something you could not obtain yourself within probe safety: an account or host you cannot reach, a log or dump only the user can export, permission for a destructive or security-weakening probe, a version of the artifact you do not have. An exhaustion report ends on that one unblocker, never on a list of things you could have tried yourself.

## Common rationalisations

| Excuse                                    | Reality                                                                  |
| ----------------------------------------- | ------------------------------------------------------------------------ |
| "It's simple, no process needed"          | Simple bugs have root causes too, and the process is fast for them.      |
| "Emergency, no time"                      | Systematic is faster than thrashing.                                     |
| "I'll write the test after the fix works" | A test written after may pass with the fix reverted; it locks nothing.   |
| "The failing test is probably wrong"      | Prove it. If it is wrong, fix the test; never skip or delete it.         |
| "It's flaky, ignore it"                   | An unclassified flake is a hidden bug report; see [flaky.md](flaky.md). |
| "Works on my machine"                     | Environments differ; that difference is the lead.                        |
| "I see the problem"                       | Seeing the symptom is not understanding the cause.                       |
| "I'll list the options and let them pick" | Choosing among causes is your job; only the fix is theirs to approve.    |

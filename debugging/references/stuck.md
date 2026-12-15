# When stuck

Two failed rounds usually mean the real cause sits in a category you have not imagined, and more time inside the current mental model is wasted. This file holds the escalation ladder: reframe, question the architecture, then ask the user.

## The counter

Keep a failed-round counter in the ledger. A round fails when it ends without a confirmed or refuted hypothesis, or when every hypothesis is refuted and no new lead appears. Separately, count **fixes attempted**: a fix that did not remove the bug counts even if its hypothesis looked confirmed.

| Situation                                                                    | Action                                                      |
| ---------------------------------------------------------------------------- | ----------------------------------------------------------- |
| One failed round, new distinguishing evidence in hand                        | One more round with a refined set; no reframe yet           |
| Two consecutive failed rounds                                                | Reframe now                                                 |
| Two failed rounds and the hypotheses are variations of one another           | Reframe now                                                 |
| About two hours on the same bug, whatever the count                          | Reframe now                                                 |
| Three fixes attempted and failed, each exposing a new problem somewhere else | Question the architecture with the user before a fourth fix |
| Two more failed rounds after a reframe                                       | Escalate to the user                                        |

## Reframe: three orthogonal framings

A single analysis inherits the framing of whoever asked, blind spots included. Three deliberately orthogonal framings force the analyses apart, and where they agree across frames is where the signal is.

Give each framing the bug description and **all evidence so far, verbatim, with file:line references**.

**A. Obvious but missed.** What would a senior engineer spot in 30 seconds? Typos, off-by-one, wrong variable, constant or import; a stale cache or build; the wrong file edited, the wrong process or instance inspected; the test harness running different code than the app; editing `src/` while `dist/` runs. Return three candidates ranked, one sentence each on why the evidence fits.

**B. System boundary.** What if the bug is not in the code being read but at a seam? A third-party SDK that contradicts its docs; middleware that mutates a request or response; a proxy or gateway that rewrites headers or bodies; build-time versus runtime env resolution; module load order; a shared-library or ABI mismatch (system versus bundled, glibc versus musl, native addons); the wrong transport (HTTP/1.1 versus 2, TLS negotiation). Return three candidates, each naming the boundary and the contract assumption that may be violated.

**C. Violated invariant.** Which assumptions held as true might be false? List the five most load-bearing assumptions behind the current hypotheses; for each, the smallest runtime query that would falsify it and the observable expected if it holds versus fails. At least one query should be decisive.

### How to run it

- If an `advisor` tool is available, call it first with the ledger evidence in view; it may collapse the problem in one step.
- Where subagents are allowed, run the three framings in parallel, one agent each (an `oh-my-claudecode:tracer` lane, or a general agent given the framing text), with a model pinned per the user's usage rules. Each returns its candidates and is told not to edit code.
- Otherwise run the three framings yourself, one after another, writing each out in full before starting the next so the earlier one cannot bleed into the later.

### Synthesis

Do not pick the top candidate of one framing; that throws away the point of three.

1. **Agreement**: which candidates appear in two or more framings? Independent agreement across orthogonal frames is strong signal and usually the bug.
2. **Disagreement**: where framings conflict is genuine uncertainty that runtime evidence, not more reasoning, must settle; each conflict becomes a distinguishing query.
3. **Falsification queries**: take framing C's decisive queries verbatim into the next round's plan.
4. **New hypothesis set**: at least three, drawn from the agreements (the likely cause) and the disagreements (so the next round's evidence resolves them).
5. Record the reframe in the ledger and **reset the failed-round counter**. Return to probing.

### Rebuttal before closing

Before declaring a leader confirmed, let the strongest remaining alternative present its best case against it: the evidence it predicts that the leader does not explain, or a prediction the leader made that failed. The leader must answer with evidence, not assertion; if the rebuttal weakens it, re-rank. Two "different" hypotheses that reduce to one mechanism merge, and you say so; two that sound alike but imply different next probes stay separate.

## Question the architecture

Three failed fixes with this pattern signal a wrong design, not a wrong hypothesis:

- each fix reveals new shared state, coupling or breakage in a different place;
- fixes would need a large refactor to land;
- each fix creates a new symptom elsewhere.

Stop fixing. Ask whether the pattern is sound at all or kept by inertia, and whether a refactor beats continued symptom repair. Take it to the user before attempting a fourth fix.

## Escalate to the user

Ask only when one of these holds:

- evidence is exhausted, contradictions remain, and the next step is a decision with policy weight (patch a third-party SDK, wrap it, or change the architecture);
- several valid fixes differ in scope or risk and the user's preference decides;
- the fix would change behaviour the end user sees;
- two more rounds failed after a reframe.

Do not ask when the reframe has not been tried, when one more runtime query would answer it, when asking permission for the obvious, or out of fatigue.

Use the session's question tool, one decision per question, with:

- **What we know**: verbatim facts with sources, what the evidence rules in and rules out.
- **The decision**: the fork, in one sentence.
- **Options**: each with what it does, scope, risk and effort; only options you can actually carry out.
- **Recommendation**, always, with its confidence and the context that would change it.

After the answer: a chosen option still needs runtime evidence that the cause it fixes is the cause in play (back to confirmation); new context from the user updates the hypotheses; "I'm not sure either" means gather more evidence, not more opinions.

## Verification review is a different tool

Reframing is for a stuck root-cause hunt. When the deliverable is an artifact (an extraction, an audit, a reverse-engineering write-up) and you want a skeptical check before calling it done, use the single late reviewer described in `partial-evidence.md`. A reframe run on a finished artifact returns three "what if you tried" tangents; a review run on a stuck hunt returns "the evidence is incomplete", which you already knew.

# The Gates

The gates govern how the ledger is read and written so the three deathloops cannot fire. The record (`record.md`) gives them something true to enforce; without them it is a diary nobody reads.

## The six gates

### Gate 1 — Read before act

Before any attempt or decision, read Established facts, Attempts and Decisions. Acting without this read starts all three deathloops.

- Before an attempt: check Attempts for the same or a trivially similar approach.
- Before a decision: check Decisions for an existing settled decision on the same point.
- Before deriving a fact: check Established facts; if it is there, use it.
- Before a spec change: check the Spec change log and Decisions for the recent history of this point, so a reversal is caught (Gate 5).

### Gate 2 — Write after act

Immediately after any attempt, decision, or spec change, record outcome, verbatim evidence and reason (from->to for a spec change); real-time, not batched. Unrecorded, an attempt becomes a blind retry, a decision a re-litigation, a spec change a hidden flip-flop.

### Gate 3 — Failure quarantine (kills blind retry)

A failed attempt is quarantined with its reason. To retry it or a trivial variant, state **new evidence** bearing on why it failed (see the new-evidence test). Without it, pick a different approach and record it as a new attempt.

### Gate 4 — Settled-decision gate (kills re-litigating)

A settled decision is closed with rationale and evidence. Re-opening needs **new evidence that contradicts the rationale**, not the same reasoning re-run or a preference.

- New evidence contradicts the rationale: re-open, record the new evidence, make a new decision, and mark the old one superseded (keep it).
- No new evidence: the decision stands; build on it.

### Gate 5 — Flip-flop detection (kills spec flip-flopping)

The spec change log makes indecision visible. After each spec change, scan the recent history of that point for a **flip-flop**:

- A reversal: the change returns to a state just left (A->B, then B->A).
- A return to a previously rejected option.
- The same decision point changed repeatedly (a high churn count).

The user's own rulings count. When a new ruling reverses or replaces a SETTLED decision (for example "retitle-only" then "merge"), write it to the spec change log as `from -> to` and cite both decision ids before you act on it, then run this scan. A reversal recorded only as another decision is invisible to the scan.

On a flip-flop, surface it to the user non-judgmentally, with the history: "This is the Nth change to X: A->B->A. This looks like flip-flopping. Let's settle X with a durable rationale before continuing." Then record a settled decision with rationale and re-open condition. The gate mirrors the user's indecision as well as guarding the agent: make the oscillation visible, never silently absorb another reversal.

### Gate 6 — Mechanical guards (dead ends already paid for)

Each guard retires a failure already logged on this machine; apply it every time, not on suspicion.

- **Compare identity, not formatting.** A census or before/after check compares bytes, SHA256, or full-precision instants (`ticks`, ISO round-trip). Formatted date strings coerce by culture and produce false FAILs.
- **Replace paths by whole line.** Edit a path with its full surrounding line as context. A substring replacement (`sd -F 'cert\X'`) can match inside a longer path segment (`Concert\X`) and silently corrupt it.
- **Absence needs its search quoted.** A "not found / does not exist" claim records the exact command, the roots searched, and the hit count. An empty result from a summary or a narrow search is a hypothesis, not a fact. Verify a subagent's not-found against the primary source yourself (path + pattern) before telling the owner anything is missing.
- **Coverage before deletion.** A source is deleted only when every title or track in it is matched by a kept output, or the owner has approved losing the unmatched part by name. A backup counts only after `Test-Path` plus a size measure prove it is on disk. A blocked check (encryption, tool failure) is a stop, never a pass.

## The new-evidence test (the shared rule)

Gates 3 and 4 turn on one question: _what is actually new?_

- Counts: a new observation (a value you had not seen), a changed condition (the environment, input, or state is different), or a falsified assumption (something you relied on is now shown false).
- Does not count: re-deriving the same logic, re-reading the same source, a feeling, or "let me just try again".

Write the new evidence in the ledger before revisiting. If you cannot name it, you are in a deathloop: choose a different path.

## Re-entry protocol (the across-turns guarantee)

On resume, after compaction, or on a new turn picking up this work:

1. Read the ledger first, before any action.
2. Reconstruct state from it: Established facts (do not re-derive), Attempts (do not blindly retry quarantined ones), Decisions (do not re-litigate settled ones), Spec change log (do not silently re-flip-flop), Resume point (where to resume).
3. After an interrupt or restart, check live processes, partial outputs and remote objects before resuming, and write what you find into the ledger. Why: the ledger can be older than the disk; an interrupted run had left a script and its `ffmpeg` child running, and a relaunch would have doubled them.
4. Continue from the section's `next:`; never restart or re-derive what the ledger holds.

## How the gates map to the deathloops

| Deathloop                            | Gates that kill it                                                                           |
| ------------------------------------ | -------------------------------------------------------------------------------------------- |
| Blind retry of a failed attempt      | Read-before-act (see the quarantine) + Failure quarantine (new evidence to retry)            |
| Re-litigating settled decisions      | Read-before-act (see the settled decision) + Settled-decision gate (new evidence to re-open) |
| Spec flip-flopping (user indecision) | Spec change log + Flip-flop detection (surface the oscillation, settle durably)              |

Write-after-act keeps the gates supplied; re-entry keeps them alive across turns.

## Enforcement is discipline, not tooling

The gates are behavioral rules for any agent in any harness. Hooks or pre-action checks may reinforce them (for example, block an action matching a quarantined attempt unless new evidence is recorded), but they work without tooling.

## When a gate blocks you

A gate stopping you (retry or re-open without new evidence, a detected flip-flop) is the ledger working. Record the blocked impulse so it is not silently re-attempted, then choose a different approach or escalate to the user if genuinely stuck. Never bypass the gate.

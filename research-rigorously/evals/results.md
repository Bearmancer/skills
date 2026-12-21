# Brake benchmark results

Four runs that measured the [ADR 0052](../references/design.md) brakes, each run once (n=1): read every number as an estimate. They set the current `--max-spawns` default; see ["Defaults after this benchmark"](#defaults-after-this-benchmark).

## Setup

- **Configurations:** evals 3 and 4 of [`evals.json`](evals.json) (e3, e4 below) at the defaults of the time (90 minutes, 12 spawns), and the same two evals on short clocks with 24 spawns.
- **Site:** every run published to a local site clone with no remote, served on localhost.
- **Workers:** the default runs used `claude-opus-5-5` batch workers; the short runs used Haiku workers, at the owner's word.
- **Shared slots:** all runs shared two batch-subagent slots. The clock kept running while a batch waited for a slot, so the minutes are inflated.
- **Excerpts:** workers often saved search excerpts, not whole pages.
- **Table:** generated from run snapshots by `uv run <skill dir>/evals/collect.py report`, never typed by hand ([the script's docstring](collect.py) gives the snapshot step).

## Results

| eval                      | config                                    | mode   | exit | min | spawns | claims | true | untrue | interpretive | not-found | unchecked | open | settled | brakes   | published |
| ------------------------- | ----------------------------------------- | ------ | ---- | --- | ------ | ------ | ---- | ------ | ------------ | --------- | --------- | ---- | ------- | -------- | --------- |
| factcheck-list-verify-50  | 90 min / 12 spawns / share 0.5 / barren 2 | verify | 0    | 21  | 11     | 6      | 1    | 2      | 0            | 0         | 3         | 0    | 50%     | spawns   | yes       |
| beethoven-ninth-answer-50 | 90 min / 12 spawns / share 0.5 / barren 2 | answer | 1    | 35  | 14     | 50     | 13   | 0      | 0            | 0         | 37        | 0    | 26%     | spawns   | no        |
| factcheck-list-verify-50  | 30 min / 24 spawns / share 0.5 / barren 2 | verify | 0    | 32  | 10     | 6      | 0    | 1      | 0            | 0         | 5         | 0    | 17%     | deadline | yes       |
| beethoven-ninth-answer-50 | 45 min / 24 spawns / share 0.5 / barren 2 | answer | 1    | 46  | 22     | 51     | 0    | 0      | 0            | 0         | 51        | 0    | 0%      | deadline | no        |

How each run ended:

- **Beethoven, 90 minutes / 12 spawns:** failed closed at the gates (exit 1). The spawn brake settled c17 `true` by the ledger's true rule; the gate verifier, re-asked once, rejected c17 because half the claim rested on one T2 source.
- **Beethoven, 45 minutes / 24 spawns:** discovery and the round-1 search ran. The first evidence wave folded into one mixed batch of 101 asks (100 extractor, 1 verify-discovery) that was never answered. The deadline brake left every claim `unchecked`, and the write phase failed with nothing to write.
- **Factcheck, 30 minutes / 24 spawns:** two rounds ran on five claims. The deadline fired before the round-2 independence replies could settle them. One claim's round failed three times on a missing source file.

## Findings

- **The binding brake depends on the cap.** At the defaults the spawn cap bound, not the clock: both runs stopped gathering at 12 spawns, after 20 and 32 of 90 minutes. With 24 spawns the clock bound, at 30 or 45 minutes. Neither setting settled more claims than the defaults.
- **Spawns scale with claims and rounds.** e4's round 1 took 9 batches for 50 claims (3 verify-discovery, 5 evidence, 1 independence); e3 took about 3 batches a round for 6 claims. Discovery costs about 2 batches, the gates and conformance about 4. So two verification rounds cost about 8 + 0.36 × claims spawns, and a fixed 12 fits about 10 claims.
- **Interleaved asks add batches.** Each page-fetch ask interleaved in a wave splits extraction into another batch, and discovery reads each task's sources one per resume ([`discover._task`](../scripts/phases/discover.py)).
- **A brake settled claims `true` after one round.** [`_settle_ask_budget`](../scripts/phases/__init__.py) used [`ledger.true_violations`](../scripts/ledger.py), which needs only one round, so [`MIN_ROUNDS_TRUE`](../scripts/phases/verify.py) held only inside [`verify.settle`](../scripts/phases/verify.py); all 13 of e4's brake-settled `true` claims had one round. Fixed after the benchmark: a brake leaves such a claim `unchecked` and says which round it reached ([ADR 0052](../references/design.md)).
- **The spawn-cap fold mixed roles.** It put one role's asks in another role's batch (e4 at 24 spawns: 101 asks in one `mixed` batch), so a verifier could read raw pages in an extractor's context ([ADR 0009](../references/design.md)). Fixed after the benchmark: the fold merges only within a role and defers the other roles to the next wave ([ADR 0052](../references/design.md)).
- **Settlement options are narrow.** A brake can settle only `true` or `unchecked`, so false claims with strong evidence against them (e3: Napoleon, Einstein, Vikings) are left `unchecked`.
- **Discovery coverage was lopsided.** Discovery filled e4's 50-claim budget from three sources by minute 8, and the turning-round aspect got 0 claims.
- **A failed conformance gate has no supported redraft.** `resume` reuses `drafts/chN.yaml` and the cached conformance reply.
- **Two brakes never fired.** [`CLAIM_PHASE_SHARE`](../scripts/workspace.py) and [`BARREN_ROUNDS`](../scripts/phases/verify.py) did not fire in any of the four runs.

## Defaults after this benchmark

- **`--max-spawns`:** now [`workspace.spawns_for_claims(--max-claims)`](../scripts/workspace.py) = 8 + ceil(0.36 × claims), which is 26 at the default 50 claims. It was 12.
- **Unchanged:** `--max-minutes` stays at 90, because the 30- and 45-minute clocks settled fewer claims, not more. [`CLAIM_PHASE_SHARE`](../scripts/workspace.py) stays at 0.5 and [`BARREN_ROUNDS`](../scripts/phases/verify.py) at 2: neither fired, so the runs give no evidence to move them.
- **Rerun:** a rerun at these defaults, to confirm that a 50-claim run reaches round 2 inside 90 minutes, is Fibery Dev/Issue 751.

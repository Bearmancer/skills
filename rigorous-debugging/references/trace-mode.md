# Trace mode: explain why, without fixing

Use this when the question is causal ("why did the benchmark regress 25%?", "why did this job run twice?", "given this output, what produced it?") and the user wants an explanation, not a code change. It applies to runtime bugs, performance and resource behaviour, config or orchestration behaviour, experiment results, and postmortems. Stay in the explanation; if a fix is wanted afterwards, enter the loop at [SKILL.md step 3](../SKILL.md#3-build-a-red-capable-feedback-loop) with the trace as input.

## Contract

Keep these apart throughout:

1. **Observation**: what was actually seen, restated precisely, without interpretation. Do not rewrite it to fit a theory.
2. **Hypotheses**: competing explanations, deliberately different.
3. **Evidence for** each.
4. **Evidence against, and gaps**, for each.
5. **Current best explanation**, provisional if uncertainty remains.
6. **Critical unknown**: the single missing fact keeping the top explanations apart.
7. **Discriminating probe**: the cheapest next step that would collapse that uncertainty.

Separate confirmed facts from inference and from open questions. Correlation, proximity and stack order are not causation without evidence.

## Default lanes

Unless the question suggests a better split, use three:

1. **Code path / implementation cause.**
2. **Config, environment or orchestration cause.**
3. **Measurement, artifact or assumption mismatch**: the verification method is wrong, not the system. Examples: a query reuses one key across distinct entities, tenants or streams; a filter does not match the schema's grain; a column or catalog name assumed portable across runtimes. For a cross-entity discrepancy, audit the premise first: enumerate the entity dimensions and check whether a zero-row or mismatch result came from applying one key across many entities.

Each lane gathers evidence for and against, ranks its evidence on the [strength ladder](setup-and-evidence.md#strength-ladder-strongest-first), names its critical unknown and its best probe, and states a confidence.

Where subagents are allowed, run one tracing agent per lane in parallel (model pinned per the user's usage rules), each told to own exactly one lane, never to edit code, and to return the lane structure above. Otherwise work the lanes in sequence yourself.

## Cross-check lenses

After the first pass, pressure-test the leaders where it can surface something missed:

- **Systems**: queues, retries, backpressure, feedback loops, upstream and downstream dependencies, coordination effects.
- **Premortem**: assume the current best explanation is wrong or incomplete; what would embarrass this trace later?
- **Science**: controls, confounders, measurement bias, alternative variables, falsifiable predictions.

## Rebuttal and convergence

Let the strongest non-leading explanation challenge the leader with its best evidence; the leader answers with evidence or is re-ranked. Merge explanations only when they share one causal mechanism or are backed by independent evidence streams pointing at the same cause; similar wording is not convergence. Keep apart explanations that imply different next probes.

Say explicitly why each explanation moved down: contradicted by stronger evidence, lacked its predicted observation, needed extra assumptions, explained fewer facts, lost the rebuttal, or merged into a stronger parent.

## Report

```
### Observed result
### Ranked hypotheses
| Rank | Hypothesis | Confidence | Evidence strength | Why it leads or trails |
### Evidence for, by hypothesis
### Evidence against and gaps, by hypothesis
### Rebuttal round
### Convergence and separation notes
### Most likely explanation
### Critical unknown
### Recommended discriminating probe
### Further lanes (only if uncertainty stays high)
```

Keep a ranked shortlist even when one explanation dominates. Never end with "not sure"; end with the best current ranking, the critical unknown and the probe.

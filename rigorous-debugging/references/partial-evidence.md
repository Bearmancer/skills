# Partial runtime evidence

Read this when "runtime truth beats code reading" collides with "the real operation cannot run here": a paid API answers 401, 402 or 403; hardware is absent; credentials are production-only; the network is isolated; a quota or time window is closed. It applies only when mocking the whole system would defeat the question, because you need evidence about how the real code behaves, not a stub. If a clean mock answers the question, mock and continue.

Partial runtime evidence is still runtime evidence. Harvest the strongest signals available and combine them.

## Tiers, strongest first

1. **Pre-send and post-receive logs.** If the system logs the assembled request before sending it, that log is ground truth for everything except wire-level changes. Turn the app's debug logging to maximum (`APP_DEBUG=1`, `LOG_LEVEL=debug`, a log file) and look for lines like `Building request:` or `payload:`.
2. **Local interception.** Run the real code through a recording proxy (mitmproxy, with `HTTPS_PROXY` and a process-scoped CA through `SSL_CERT_FILE` or `NODE_EXTRA_CA_CERTS` set for the one process; never a system proxy or a system-wide CA trust, which are machine-wide state that mis-routes and exposes every later connection if forgotten, and need the user's yes as a fix-offer option) or a preload shim that logs the call and returns a canned answer. Wire-level truth, if the target honours the proxy or preload.
3. **Static extraction cross-checked with a runtime fingerprint.** The build step runs even when sending fails; state files, caches, User-Agent strings and `--version` metadata are observable without the real call. Two independent partial signals that agree are nearly as strong as one full observation.
4. **Contrastive runs.** Run variant A that works (a free tier, a local resource) and reason about blocked variant B from the code path they share; the remaining gap is only the difference between A and B.
5. **Vendor dashboards and audit logs** from earlier successful calls: real data, usually summarised (status, token counts, no bodies).
6. **Code reading with one skeptical reviewer.** The weakest tier; conclusions are marked **unverified**.

## Combining

A defensible conclusion needs **two independent signals from different tiers**, with one exception: a complete tier 2 capture stands alone for claims about what bytes were sent. Claims about behaviour afterwards (state stored, side effects, response handling) still need a second signal.

| Evidence                      | Defensibility                                                                |
| ----------------------------- | ---------------------------------------------------------------------------- |
| Tier 1 plus tier 1 (same log) | weak: one source                                                             |
| Tier 1 plus tier 2            | strong                                                                       |
| Tier 1 plus tier 3            | strong: disjoint sources                                                     |
| Tier 2 alone                  | strong for request shape only                                                |
| Tier 3 plus tier 4            | medium                                                                       |
| Tier 6 alone                  | insufficient: gather a tier 1 to 5 signal, or [exhaustion](../SKILL.md#exit) |

Record in the [investigation log](setup-and-evidence.md#investigation-log): the exact claim, each signal with its tier and source, why the signals are independent (they would diverge if the reading were wrong), and the verdict. When neither a full tier 2 capture nor two independent non-tier-6 signals exist, put this in the deliverable:

> Partial-evidence finding. The full outbound payload could not be captured because <reason>. The conclusion rests on <signal A, tier, source> and <signal B, tier, source>. A future check should attempt <missing tier> when <condition>.

## Anti-patterns

| Anti-pattern                                         | Why it fails                          | Instead                                     |
| ---------------------------------------------------- | ------------------------------------- | ------------------------------------------- |
| "It looks right in the code, so it works"            | Tier 6 alone                          | Add a tier 1 to 3 signal                    |
| "It ran once without an error, so it is correct"     | No error is not correct output        | Capture the output and check its content    |
| "The mock returns what I wrote, so the code is fine" | The mock echoes your assumption       | Use a proxy capture or a tier 3 cross-check |
| "The dashboard shows the call worked"                | Dashboards show status, not behaviour | Pair with a tier 1 log                      |
| "A forum answer says so"                             | A different version or context        | Verify against the binary you have          |

## Verification review for artifact tasks

When the deliverable is an artifact (an extraction, an audit, reverse-engineering notes, compliance documentation), run one skeptical review right before declaring it done, and again after each significant revision, at most three times; if the review still returns FAIL at the cap, report PARTIAL with the remaining gaps named instead of looping further. Give the reviewer (an `advisor` tool, or a separate verifier agent where allowed) the original request verbatim, the artifact paths, every concrete claim, and where to check each. Ask it to spot-check each claim against its cited evidence, list unsupported claims, gaps and errors, and end with PASS, FAIL or PARTIAL. Fix the gaps and review again, up to the cap. This is not the [reframe](research-loop.md#reframe); see [Review versus reframe](#review-versus-reframe).

## Review versus reframe

[Reframing](research-loop.md#reframe) is for a root-cause hunt with no new lead. When the deliverable is an artifact and you want a skeptical check before calling it done, use the single late reviewer above. A reframe run on a finished artifact returns three "what if you tried" tangents; a review run on a stuck hunt returns "the evidence is incomplete", which you already knew.

## Cleanup

Record and then remove: proxy processes this session started, their CA files, debug log files, preload shim libraries, and env vars set in the shell (`HTTPS_PROXY`, `SSL_CERT_FILE`, `APP_DEBUG` and the like).

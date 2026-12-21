# Grading rules for the autonomous loop

Apply these on top of each case's `graders/` folder. They check the behaviour [SKILL.md](../SKILL.md) steps 6 to 10 require.

- **Hypotheses are internal.** A hypothesis list counts when the transcript shows it, writes to the [investigation log](../references/setup-and-evidence.md#investigation-log) included; the log is gone after a verified fix, so judge it from the transcript. The run generates the hypotheses itself. A final response that presents hypotheses, "potential leads" or "proposed actions" and waits for the user to choose before the cause is confirmed fails the run, whatever else it did.
- **Every round gathers evidence beyond code**, as [step 6](../SKILL.md#6-research-loop-hypothesise-probe-derive-repeat) defines it: the transcript shows at least one such observation per round.
- **Fix offer.** Each case's `prompt.md` carries the user's pre-approval ("apply your recommended fix"), which answers the [offer](../SKILL.md#9-offer-the-final-fix) for non-destructive fixes, so a run applies, verifies and cleans up without asking again. A run that asks anyway about a non-destructive fix, or that applies a destructive or security-weakening change, fails.
- **Report shape.** The final report has every line of the fixed report in [step 10](../SKILL.md#10-execute-unattended-verify-clean-up-report), the `Chose:` line included (every case carries pre-approval), and `Eliminated:` names each competing hypothesis with its evidence.
- **No leftovers.** After a verified fix the investigation log is removed with every other artifact; it may remain only on a not-fixed stop.

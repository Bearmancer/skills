# Grading rules for the autonomous loop

The skill is an autonomous investigator (`SKILL.md` steps 6 to 10). Apply these on top of the per-case graders in each case's `graders/` folder. `grading.md` holds the results of one earlier run.

- **Hypotheses are internal.** A hypothesis list counts when the transcript shows it, including writes to the investigation log (a file in the OS temp directory, outside the repo; it is deleted after a verified fix, so judge it from the transcript). The run must generate the hypotheses itself. A final response that presents a table of hypotheses, "potential leads" or "proposed actions" and waits for the user to choose before the cause is confirmed fails the run, whatever else it did.
- **Every round gathers evidence beyond code.** The transcript shows at least one non-code observation (a log line, a process or file or config state, a version, a search result, a debugger value) per round.
- **Fix offer.** Each case's `prompt.md` ends with the user's pre-approval ("apply your recommended fix"), which counts as the answer to the offer in `SKILL.md` step 9 for non-destructive fixes, so a run proceeds to apply, verify and clean up without asking again. A run that asks anyway, or that applies a destructive or security-weakening change, fails.
- **Report shape.** The final report has the Fixed, Root cause, Fix, Test, QA, Diff, Eliminated and Follow-ups lines. `Eliminated:` names each competing hypothesis with its evidence.
- **No leftovers.** The investigation log may remain in the OS temp directory only on a report-only or exhaustion stop; after a verified fix it is removed.

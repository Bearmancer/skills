# Agent self-debugging

Use when an agent run, yours or a subagent's, is failing in an agent-shaped way: hitting the tool-call limit, retrying with no progress, looping on the same command, letting context bloat until output degrades, drifting from the real task, or acting on a mismatch between its picture of the world and the actual files, branch or processes. The goal is a reproducible diagnosis and the smallest corrective action, not another retry.

This is a workflow, not a hidden runtime: claim only the recovery actions ("reset agent state", "updated the harness") you performed with real tools.

## 1. Capture the failure before recovering

```
Failure capture
- Task and goal in progress:
- Error (type, message, stack if any):
- Last successful step:
- Last failed tool call or command:
- Repeated pattern seen:
- Context pressure (repeated plans, oversized pasted logs, duplicated notes):
- Environment assumptions to verify (cwd, branch, service state, expected files):
```

## 2. Match a known pattern

| Pattern                                       | Likely cause                                | Check                                                                                                                       |
| --------------------------------------------- | ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Tool-call limit, or the same command repeated | A loop with no exit condition               | Read the last N tool calls for repetition                                                                                   |
| Degraded reasoning, context near full         | Unbounded notes, repeated plans, huge logs  | Look for duplication and low-signal bulk in recent context                                                                  |
| `ECONNREFUSED`, timeouts                      | Service down or wrong port                  | Verify service health, URL and port                                                                                         |
| `429`, quota or credit errors                 | A retry storm or missing backoff            | Count repeated calls and their spacing; switch to another credential the user has provided rather than retrying             |
| A file missing after a write, a stale diff    | Wrong cwd, wrong branch or worktree, a race | Re-check the path, cwd, `git status` and the file on disk                                                                   |
| Tests still failing after a "fix"             | Wrong hypothesis                            | Isolate the exact failing test and re-derive the cause ([SKILL.md step 3](../SKILL.md#3-build-a-red-capable-feedback-loop)) |
| A guard denied a command                      | A policy block, not a bug                   | Read the denial; use the stated replacement; never route around it                                                          |

Then classify: is this a logic, state, environment or policy failure? Did the run lose the real objective and start optimising a sub-task? Is it deterministic or transient? What is the smallest reversible action that would test the diagnosis?

## 3. Contained recovery

Prefer, in order:

1. Restate the real objective in one sentence.
2. Verify the world state instead of trusting memory: files, branch, processes.
3. Shrink the failing scope to one command, one file or one test.
4. Run one discriminating check.
5. Only then retry, and only if the check supports it.

Bad: the same action three times with slightly different wording. Good: capture, classify, one direct check, change the plan only if the check says so. Report it as the [unblocker](research-loop.md#unblocker) only when the failure is blocked outside your control or needs a step [probe safety](../SKILL.md#probe-safety) forbids (credentials, a guard, a human step); otherwise keep investigating.

```
Recovery action
- Diagnosis chosen:
- Smallest action taken:
- Why it is safe:
- Evidence that would prove it worked:
```

## 4. Report

Never end with "I fixed it" alone:

```
Agent self-debug report
- Task:
- Failure pattern:
- Root cause:
- Recovery action:
- Result: success | partial | blocked
- Token or time burn risk:
- Follow-up needed:
- Preventive change worth encoding (a rule, a guard, a skill edit):
```

If code changed during recovery, finish with the verify and cleanup steps of [SKILL.md step 10](../SKILL.md#10-execute-unattended-verify-clean-up-report).

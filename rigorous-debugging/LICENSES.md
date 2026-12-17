# Sources and licenses

This skill merges seven debugging skills. Every file here was rewritten for this skill (modified), except where a script header says it was copied. The autonomous-loop rewrite modified `SKILL.md`, `references/setup-and-evidence.md`, `references/fix-and-verify.md`, `references/feedback-loops.md`, `references/build-errors.md`, `references/partial-evidence.md`, `references/agent-self-debug.md`, `references/trace-mode.md`, `references/tools/browser.md` and the `evals/` grading files, replaced `references/stuck.md` with `references/research-loop.md`, and added `references/hypothesis-sources.md`, `references/performance.md` and `references/windows-shell.md`.

| Source                                                                                                                                                     | Upstream                                                                                    | License                                | Used for                                                                                                                                                                                                                                                                                                                               |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | -------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| omo `debugging`                                                                                                                                            | `code-yeongyu/oh-my-openagent`, `packages/shared-skills/skills/debugging` at `a101eccd`     | Sustainable Use License 1.0 (below)    | Phase structure, environment map, journal discipline, orthogonal hypothesis axes, reframe framings, escalation format, toggle proof, owner test, QA playbook, silent-failure scan, cleanup gates, flaky triage, partial evidence, runtime and tool references, `scripts/dap.mjs`, `scripts/dap.test.ts`, `scripts/fixture-adapter.mjs` |
| ECC `agent-introspection-debugging`, `orch-fix-defect`, `build-error-resolver`, `build-fix`, `error-handling` (scoped out except its no-silent-catch rule) | `affaan-m/ECC`, npm `ecc-universal` 2.2.3                                                   | MIT, Copyright (c) 2026 Affaan Mustafa | `references/agent-self-debug.md`, `references/build-errors.md`, fix-first regression test                                                                                                                                                                                                                                              |
| Matt Pocock `diagnosing-bugs`                                                                                                                              | `mattpocock/skills`, `skills/engineering/diagnosing-bugs` at `665a2d04`                     | MIT, Copyright (c) 2026 Matt Pocock    | Feedback-loop gate, minimise, falsifiable hypotheses, tagged debug logs, correct seam, redaction, `scripts/hitl-loop.template.sh`                                                                                                                                                                                                      |
| Addy Osmani `debugging-and-error-recovery`                                                                                                                 | `addyosmani/agent-skills`, `skills/debugging-and-error-recovery` at `57d90c8b`              | MIT, Copyright (c) 2025 Addy Osmani    | Stop-the-line, layer triage trees, untrusted error output, non-reproducible bug tree                                                                                                                                                                                                                                                   |
| oh-my-claudecode `trace` and the `tracer` and `debugger` agents                                                                                            | `Yeachan-Heo/oh-my-claudecode` 5.8.10                                                       | MIT, Copyright (c) 2025 Yeachan Heo    | `references/trace-mode.md`, evidence-strength ladder, disconfirmation, rebuttal round, lenses, 3-to-5 ranked hypotheses, circuit breaker                                                                                                                                                                                               |
| superpowers `systematic-debugging`                                                                                                                         | `obra/superpowers`, `skills/systematic-debugging` at `522986da`                             | MIT, Copyright (c) 2025 Jesse Vincent  | Iron law, pattern analysis, boundary instrumentation, backward root-cause tracing, defence in depth, condition-based waiting, question-the-architecture rule, red flags and rationalisations, `scripts/find-polluter.sh`                                                                                                               |
| wshobson `debugging-strategies`                                                                                                                            | `wshobson/agents`, `plugins/developer-essentials/skills/debugging-strategies` at `13703c9c` | MIT, Copyright (c) 2024 Seth Hobson    | Heap-snapshot leak detection in `references/runtimes/node.md`, `pdb.post_mortem` in `references/runtimes/python.md`                                                                                                                                                                                                                    |

Resolved conflicts: hypotheses are generated by the skill itself, three to five at a time across orthogonal axes, and tested one variable at a time; hypothesis formation waits for a red-capable command; the hypothesis list is an internal working record, never a deliverable or a request for approval; the research loop derives new hypotheses from new evidence and ends only when the cause is confirmed with every alternative eliminated or when a full round yields nothing new (then it reports the eliminated list and the cheapest unblocker); probes are read-only or reversible and never destructive or security-weakening; the final fix is prepared and proven first, then offered through the question tool, then applied unattended once approved; the session journal is a self-kept investigation log in the OS temp directory (the skill no longer depends on any other skill); safe-fallback error swallowing is excluded; committing follows the repository's rules.

## MIT License

Applies to the material derived from the six MIT sources above, under each source's copyright notice.

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## oh-my-openagent license (Sustainable Use License 1.0)

Notice of modification: the material derived from oh-my-openagent's `debugging` skill has been modified: rewritten, condensed, merged with the other sources, and adapted (session journal replaced by a self-kept investigation log in the OS temp directory, the stuck-hunt escalation turned into an in-loop reframe that feeds new hypotheses, empty error handlers in the scripts replaced by stderr reports, comments removed). It is distributed free of charge for non-commercial purposes. The license text follows verbatim, with only its heading levels lowered to nest here.

### License

Portions of this software are licensed as follows:

- All third party components incorporated into the oh-my-opencode Software are licensed under the original license
  provided by the owner of the applicable component.
- Content outside of the above mentioned files or restrictions is available under the "Sustainable Use
  License" as defined below.

### Sustainable Use License

Version 1.0

### Acceptance

By using the software, you agree to all of the terms and conditions below.

### Copyright License

The licensor grants you a non-exclusive, royalty-free, worldwide, non-sublicensable, non-transferable license
to use, copy, distribute, make available, and prepare derivative works of the software, in each case subject
to the limitations below.

### Limitations

You may use or modify the software only for your own internal business purposes or for non-commercial or
personal use. You may distribute the software or provide it to others only if you do so free of charge for
non-commercial purposes. You may not alter, remove, or obscure any licensing, copyright, or other notices of
the licensor in the software. Any use of the licensor's trademarks is subject to applicable law.

### Patents

The licensor grants you a license, under any patent claims the licensor can license, or becomes able to
license, to make, have made, use, sell, offer for sale, import and have imported the software, in each case
subject to the limitations and conditions in this license. This license does not cover any patent claims that
you cause to be infringed by modifications or additions to the software. If you or your company make any
written claim that the software infringes or contributes to infringement of any patent, your patent license
for the software granted under these terms ends immediately. If your company makes such a claim, your patent
license ends immediately for work on behalf of your company.

### Notices

You must ensure that anyone who gets a copy of any part of the software from you also gets a copy of these
terms. If you modify the software, you must include in any modified copies of the software a prominent notice
stating that you have modified the software.

### No Other Rights

These terms do not imply any licenses other than those expressly granted in these terms.

### Termination

If you use the software in violation of these terms, such use is not licensed, and your license will
automatically terminate. If the licensor provides you with a notice of your violation, and you cease all
violation of this license no later than 30 days after you receive that notice, your license will be reinstated
retroactively. However, if you violate these terms after such reinstatement, any additional violation of these
terms will cause your license to terminate automatically and permanently.

### No Liability

As far as the law allows, the software comes as is, without any warranty or condition, and the licensor will
not be liable to you for any damages arising out of these terms or the use or nature of the software, under
any kind of legal claim.

### Definitions

The "licensor" is the entity offering these terms.

The "software" is the software the licensor makes available under these terms, including any portion of it.

"You" refers to the individual or entity agreeing to these terms.

"Your company" is any legal entity, sole proprietorship, or other kind of organization that you work for, plus
all organizations that have control over, are under the control of, or are under common control with that
organization. Control means ownership of substantially all the assets of an entity, or the power to direct its
management and policies by vote, contract, or otherwise. Control can be direct or indirect.

"Your license" is the license granted to you for the software under these terms.

"Use" means anything you do with the software requiring your license.

"Trademark" means trademarks, service marks, and similar rights.

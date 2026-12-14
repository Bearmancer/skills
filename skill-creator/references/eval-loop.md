## Running and evaluating test cases

One continuous sequence; don't stop partway. Do NOT use `/skill-test` or any other testing skill.

Results go in `<skill-name>-workspace/`, a sibling of the skill directory, by iteration (`iteration-1/`, `iteration-2/`, etc.), one directory per test case (`eval-0/`, `eval-1/`, etc.). Create directories as you go, not upfront.

### Step 1: Spawn all runs (with-skill AND baseline) in the same turn

For each test case, spawn two subagents in the same turn, one with the skill and one without, so all finish around the same time; never baselines later.

**With-skill run:**

```
Execute this task:
- Skill path: <path-to-skill>
- Task: <eval prompt>
- Input files: <eval files if any, or "none">
- Save outputs to: <workspace>/iteration-<N>/eval-<ID>/with_skill/outputs/
- Outputs to save: <what the user cares about — e.g., "the .docx file", "the final CSV">
```

**Baseline run** (same prompt; baseline depends on context):

- **Creating a new skill**: no skill at all. Same prompt, no skill path, save to `without_skill/outputs/`.
- **Improving an existing skill**: the old version. Before editing, snapshot the skill (`cp -r <skill-path> <workspace>/skill-snapshot/`), then point the baseline subagent at the snapshot. Save to `old_skill/outputs/`.

Write an `eval_metadata.json` per test case (assertions may be empty for now). Name each eval descriptively after what it tests, not "eval-0", and use that name for the directory. New or modified eval prompts get these files in each new eval directory; they don't carry over between iterations.

```json
{
	"eval_id": 0,
	"eval_name": "descriptive-name-here",
	"prompt": "The user's task prompt",
	"assertions": []
}
```

### Step 2: While runs are in progress, draft assertions

Use the wait: draft quantitative assertions per test case and explain them to the user; if `evals/evals.json` already has assertions, review and explain them.

Good assertions are objectively verifiable, with descriptive names that read clearly in the benchmark viewer. Evaluate subjective skills (writing style, design quality) qualitatively; don't force assertions onto human judgment.

Write the drafted assertions into the `eval_metadata.json` files and `evals/evals.json`, and explain what the viewer will show: qualitative outputs and the quantitative benchmark.

### Step 3: As runs complete, capture timing data

Each subagent completion notification carries `total_tokens` and `duration_ms`. Save them at once to `timing.json` in the run directory, one notification at a time, never batched: the notification is the only record.

```json
{
	"total_tokens": 84852,
	"duration_ms": 23332,
	"total_duration_seconds": 23.3
}
```

### Step 4: Grade, aggregate, and launch the viewer

Once all runs are done:

1. **Grade each run**: a grader subagent (or inline grading) reads `agents/grader.md`, evaluates each assertion against the outputs and saves `grading.json` in each run directory. Its expectations array must use the fields `text`, `passed`, and `evidence` (not `name`/`met`/`details` or other variants): the viewer depends on these names. Check programmatically checkable assertions with a script, not by eye: faster, more reliable, reusable across iterations.

2. **Aggregate into benchmark** from the skill-creator directory:
   ```bash
   python -m scripts.aggregate_benchmark <workspace>/iteration-N --skill-name <name>
   ```
   Run the scripts as modules (`python -m scripts.<name>`) from the skill-creator folder: they import each other as `scripts.<module>`, so running a file directly breaks the imports.
   It writes `benchmark.json` and `benchmark.md`: pass_rate, time and tokens per configuration, mean ± stddev and the delta. A hand-built benchmark.json follows the viewer's schema in `references/schemas.md`.
   Put each with_skill version before its baseline counterpart.

3. **Analyst pass**: read the benchmark data for patterns the aggregates hide (`agents/analyzer.md`, "Analyzing Benchmark Results"): assertions that always pass regardless of skill (non-discriminating), high-variance evals (possibly flaky), time/token tradeoffs.

4. **Launch the viewer** with qualitative outputs and quantitative data:
   ```bash
   nohup python <skill-creator-path>/eval-viewer/generate_review.py \
     <workspace>/iteration-N \
     --skill-name "my-skill" \
     --benchmark <workspace>/iteration-N/benchmark.json \
     > /dev/null 2>&1 &
   VIEWER_PID=$!
   ```
   For iteration 2+, also pass `--previous-workspace <workspace>/iteration-<N-1>`. The viewer skips run directories named `skill` or `inputs` and hides `transcript.md`, `user_notes.md` and `metrics.json` from output listings; never give real outputs those names.

   **Cowork / headless environments:** with no `webbrowser.open()` or no display, use `--static <output_path>` to write a standalone HTML file instead of a server. "Submit All Reviews" then downloads `feedback.json`; copy it into the workspace for the next iteration.

Always use generate_review.py for the viewer; never write custom HTML.

5. **Tell the user**, for example: "I've opened the results in your browser. There are two tabs — 'Outputs' lets you click through each test case and leave feedback, 'Benchmark' shows the quantitative comparison. When you're done, come back here and let me know."

### What the user sees in the viewer

The "Outputs" tab shows one test case at a time:

- **Prompt**: the task given
- **Output**: the files the skill produced, rendered inline where possible
- **Previous Output** (iteration 2+): collapsed, last iteration's output
- **Formal Grades** (if grading ran): collapsed, assertion pass/fail
- **Feedback**: a textbox that auto-saves while typing
- **Previous Feedback** (iteration 2+): last time's comments, below the textbox

The "Benchmark" tab shows pass rates, timing and token usage per configuration, with per-eval breakdowns and analyst observations.

Navigate with prev/next buttons or arrow keys; "Submit All Reviews" saves all feedback to `feedback.json`.

### Step 5: Read the feedback

When the user is done, read `feedback.json`:

```json
{
	"reviews": [
		{ "run_id": "eval-0-with_skill", "feedback": "the chart is missing axis labels", "timestamp": "..." },
		{ "run_id": "eval-1-with_skill", "feedback": "", "timestamp": "..." },
		{ "run_id": "eval-2-with_skill", "feedback": "perfect, love this", "timestamp": "..." }
	],
	"status": "complete"
}
```

Empty feedback means fine; focus on test cases with specific complaints.

Kill the viewer server when done:

```bash
kill $VIEWER_PID 2>/dev/null
```

---

## Improving the skill

The heart of the loop: make the skill better from the user's review.

### How to think about improvements

1. **Generalize from the feedback.** The skill will run a million times across many prompts; you iterate on a few examples only because that is fast. A skill that works only for them is useless. Instead of fiddly overfitted changes or oppressive MUSTs, try different metaphors or working patterns for a stubborn issue; it's cheap to try.

2. **Keep the prompt lean.** Remove what isn't pulling its weight. Read the transcripts, not just the final outputs: if the skill makes the model waste time on unproductive work, try removing the parts causing it. Before claiming a rewrite lost nothing, diff old vs new for tokens, facts and catalog rows; prose confidence is not coverage.

3. **Explain the why.** Today's LLMs are _smart_, with good theory of mind; given a good harness they go beyond rote instructions. Even when feedback is terse or frustrated, understand the task, why the user wrote what they wrote, and what they actually wrote, and transmit that understanding into the instructions. ALWAYS or NEVER in caps, or rigid structures, are a yellow flag: reframe and explain the reasoning instead. That is more humane, powerful and effective.

4. **Look for repeated work across test cases.** If the transcripts show every subagent independently writing similar helpers or the same multi-step approach (all 3 test cases wrote a `create_docx.py` or a `build_chart.py`), bundle that script once in `scripts/` and tell the skill to use it.

This matters, and thinking time is not the blocker: draft a revision, reread it anew, improve it, and get into the user's head to understand what they want and need.

### The iteration loop

After improving the skill:

1. Apply the improvements
2. Rerun all test cases into a new `iteration-<N+1>/` directory, baselines included. For a new skill the baseline is always `without_skill`; for an existing skill, judge whether the baseline is the user's original version or the previous iteration.
3. Launch the reviewer with `--previous-workspace` pointing at the previous iteration
4. Wait for the user to finish reviewing
5. Read the new feedback, improve again, repeat

Stop when:

- The user says they're happy
- The feedback is all empty (everything looks good)
- You're not making meaningful progress

---

## Advanced: Blind comparison

For a more rigorous comparison of two versions ("is the new version actually better?"): give both outputs to an independent agent without saying which is which, let it judge, then analyze why the winner won. Details: `agents/comparator.md` and `agents/analyzer.md`. Optional, needs subagents; the human review loop is usually enough.

---

## Description Optimization

The frontmatter description is the primary mechanism deciding whether Claude invokes a skill. After creating or improving a skill, offer to optimize it.

### Step 1: Generate trigger eval queries

Create 20 eval queries, mixing should-trigger and should-not-trigger, saved as JSON:

```json
[
	{ "query": "the user prompt", "should_trigger": true },
	{ "query": "another prompt", "should_trigger": false }
]
```

Queries must be realistic, concrete and detailed, the way a Claude Code or Claude.ai user types: file paths, personal context about the user's job or situation, column names and values, company names, URLs, a little backstory. Mix lengths, include lowercase, abbreviations, typos and casual speech, and favour edge cases over clear-cut ones (the user signs off later).

Bad: `"Format this data"`, `"Extract text from PDF"`, `"Create a chart"`

Good: `"ok so my boss just sent me this xlsx file (its in my downloads, called something like 'Q4 sales final FINAL v2.xlsx') and she wants me to add a column that shows the profit margin as a percentage. The revenue is in column C and costs are in column D i think"`

**Should-trigger** (8-10): cover different phrasings of the same intent, formal and casual; cases that don't name the skill or file type but clearly need it; uncommon uses; cases where this skill competes with another but should win.

**Should-not-trigger** (8-10): the valuable ones are near-misses sharing keywords or concepts but needing something different: adjacent domains, ambiguous phrasing a naive keyword match would trigger on, or the skill's territory in a context where another tool fits better. Never obviously irrelevant ones: "Write a fibonacci function" as a negative for a PDF skill tests nothing.

### Step 2: Review with user

Bad eval queries lead to bad descriptions, so present the set with the HTML template:

1. Read the template from `assets/eval_review.html`
2. Replace the placeholders:
   - `__EVAL_DATA_PLACEHOLDER__` → the JSON array of eval items (no quotes around it — it's a JS variable assignment)
   - `__SKILL_NAME_PLACEHOLDER__` → the skill's name
   - `__SKILL_DESCRIPTION_PLACEHOLDER__` → the skill's current description
3. Write to a temp file (e.g., `/tmp/eval_review_<skill-name>.html`) and open it: `open /tmp/eval_review_<skill-name>.html`
4. The user edits queries, toggles should-trigger, adds/removes entries, then clicks "Export Eval Set"
5. It downloads to `~/Downloads/eval_set.json`; take the most recent if several exist (e.g., `eval_set (1).json`)

### Step 3: Run the optimization loop

Tell the user: "This will take some time — I'll run the optimization loop in the background and check on it periodically."

Save the eval set to the workspace, then run in the background:

```bash
python -m scripts.run_loop \
  --eval-set <path-to-trigger-eval.json> \
  --skill-path <path-to-skill> \
  --model <model-id-powering-this-session> \
  --max-iterations 5 \
  --verbose
```

Pass the model ID powering this session (from your system prompt), so the test matches what the user experiences. Pass `--project-root` an empty scratch folder: the default is the nearest folder with `.claude/` (the main checkout inside a worktree), where an installed skill of the same name takes the trigger and scores a false miss. Failed `claude -p` runs (rate limit, API error) are left out of the trigger rate, counted in `summary.errors`, and the script exits 2; they used to score as "not triggered". Tail the output periodically to report the iteration and scores.

The loop splits the eval set 60% train / 40% held-out test, evaluates the current description (each query run 3 times for a reliable trigger rate), has Claude propose improvements from the failures, and re-evaluates each new description on train and test, up to 5 iterations. It then opens an HTML report per iteration and returns JSON with `best_description`, chosen by test score, not train score, to avoid overfitting. Never tune a description on the held-out queries: `run_loop.py` hides the `test_` keys from the history it gives `improve_description`, so keep that hiding, or the test score no longer measures anything.

### How skill triggering works

Skills appear in Claude's `available_skills` list as name + description, and Claude consults one based on that description, but only for tasks it can't easily handle alone: a simple one-step query like "read this PDF" may not trigger even a perfectly matching skill, while complex, multi-step or specialized queries reliably do. So eval queries must be substantive enough that consulting a skill helps; "read file X" is a poor test case.

### Step 4: Apply the result

Put `best_description` from the JSON output into the skill's SKILL.md frontmatter, and show the user before/after with the scores.

---

### Package and Present (only if `present_files` tool is available)

Without the `present_files` tool, skip this. With it, package the skill and present the .skill file:

```bash
python -m scripts.package_skill <path/to/skill-folder>
```

Then point the user at the resulting `.skill` file path to install it.

---

## Claude.ai-specific instructions

The core workflow is the same (draft → test → review → improve → repeat), but Claude.ai has no subagents, so:

**Running test cases**: no parallel execution. For each test case, read the skill's SKILL.md and follow it yourself, one at a time. Less rigorous (you wrote the skill and have full context), but a useful sanity check that human review compensates for. Skip baseline runs.

**Reviewing results**: without a browser (Claude.ai's VM has no display, or a remote server), skip the browser reviewer and show each test case's prompt and output in the conversation. Save a file output the user needs to see (.docx, .xlsx) to the filesystem and say where to download it. Ask inline: "How does this look? Anything you'd change?"

**Benchmarking**: skip it; baseline comparisons mean nothing without subagents. Focus on qualitative feedback.

**The iteration loop**: the same, minus the browser reviewer. Iteration directories still work if you have a filesystem.

**Description optimization**: needs the `claude` CLI (`claude -p`), only in Claude Code. Skip it on Claude.ai.

**Blind comparison**: needs subagents. Skip it.

**Packaging**: `package_skill.py` works anywhere with Python and a filesystem; the user downloads the resulting `.skill` file.

**Updating an existing skill** (rather than creating one):

- **Preserve the original name.** Keep the skill's directory name and `name` frontmatter field unchanged: installed `research-helper` gives `research-helper.skill`, not `research-helper-v2`.
- **Copy to a writeable location before editing.** The installed path may be read-only: copy to `/tmp/skill-name/`, edit there, package from the copy.
- **If packaging manually, stage in `/tmp/` first**, then copy to the output directory; direct writes may fail on permissions.

---

## Cowork-Specific Instructions

- Subagents exist, so the main workflow (parallel test cases, baselines, grading) works. On severe timeouts, run the test prompts in series.
- No browser or display: generate the eval viewer with `--static <output_path>` (a standalone HTML file) and offer the user a link to open it.
- Cowork tends to skip the viewer, so again: in Cowork or Claude Code, after running tests, ALWAYS generate the eval viewer with `generate_review.py` (never boutique HTML) BEFORE evaluating the outputs or revising the skill yourself. Get examples in front of the human ASAP!
- Feedback: with no server, "Submit All Reviews" downloads `feedback.json` as a file; read it from there (you may need to request access first).
- Packaging works: `package_skill.py` needs only Python and a filesystem.
- Description optimization (`run_loop.py` / `run_eval.py`) works in Cowork (it uses `claude -p` via subprocess, not a browser), but save it until the skill is finished and the user agrees it's in good shape.
- **Updating an existing skill**: follow the update guidance in the claude.ai section above.

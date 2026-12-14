---
name: skill-creator
description: "Personal skills under ~/.claude/skills: create, edit or improve a skill and its description. Owner rule: no test runs or evals. Not anthropic-skills:skill-creator."
---

# Skill Creator

Create new skills and improve them iteratively.

## Owner override (this host)

Do not run test cases, spawn eval subagents, execute test scripts, or open test files, output files or a browser viewer. No smoke tests, no eval viewer, no description-optimization loop. Improve the skill by reading it and reasoning about it, ship the edit, and report what would have been tested. Ask only if the owner explicitly re-enables testing.

The loop:

- Decide what the skill should do and roughly how
- Write a draft
- Create a few test prompts and run claude-with-access-to-the-skill on them
- Help the user evaluate the results qualitatively and quantitatively
  - While runs happen in the background, draft quantitative evals if none exist (use or modify existing ones), and explain them to the user
  - Show results with the `eval-viewer/generate_review.py` script, alongside the quantitative metrics
- Rewrite the skill from the user's feedback (and any glaring flaws the benchmarks reveal)
- Repeat until satisfied
- Expand the test set and try again at larger scale

Work out where the user is in this loop and help them progress. "I want to make a skill for X": narrow down the meaning, draft, write test cases, agree on evaluation, run the prompts, repeat. An existing draft: go straight to eval/iterate. "Just vibe with me, no evaluations": do that. Once the skill is done (order is flexible), offer the description improver, a separate script, to optimize triggering.

## Communicating with the user

Users range from plumbers opening their first terminal to experienced developers; most are fairly computer-literate. Read context cues when phrasing. By default, "evaluation" and "benchmark" are borderline but OK; use "JSON" and "assertion" unexplained only on serious cues that the user knows them. When in doubt, add a short definition.

---

## Creating a skill

### Capture Intent

The conversation may already contain the workflow to capture ("turn this into a skill"): extract the tools used, step sequence, user corrections and input/output formats from it first; the user fills gaps and confirms before the next step.

1. What should this skill enable Claude to do?
2. When should it trigger? (user phrases/contexts)
3. What's the expected output format?
4. Set up test cases? Objectively verifiable outputs (file transforms, data extraction, code generation, fixed workflow steps) benefit from them; subjective outputs (writing style, art) often don't. Suggest a default by skill type; the user decides.

### Interview and Research

Ask proactively about edge cases, input/output formats, example files, success criteria and dependencies. Write test prompts only after this is settled.

Use available MCPs for research (docs, similar skills, best practices), in parallel via subagents if available, otherwise inline, so you arrive with context and the user does less.

### Write the SKILL.md

From the interview, fill in:

- **name**: Skill identifier
- **description**: When to trigger and what it does. This is the primary triggering mechanism: all "when to use" info goes here, not in the body. Claude tends to "undertrigger" skills, so make descriptions a little "pushy": instead of "How to build a simple fast dashboard to display internal Anthropic data.", write "How to build a simple fast dashboard to display internal Anthropic data. Make sure to use this skill whenever the user mentions dashboards, data visualization, internal metrics, or wants to display any kind of company data, even if they don't explicitly ask for a 'dashboard.'"
- **compatibility**: Required tools, dependencies (optional, rarely needed)
- Frontmatter must pass `scripts/quick_validate.py`, or packaging fails: only `name`, `description`, `license`, `allowed-tools`, `metadata`, `compatibility`; description under 1024 characters, no angle brackets.
- **the rest of the skill :)**

### Skill Writing Guide

#### Anatomy of a Skill

```
skill-name/
├── SKILL.md (required)
│   ├── YAML frontmatter (name, description required)
│   └── Markdown instructions
└── Bundled Resources (optional)
    ├── scripts/    - Executable code for deterministic/repetitive tasks
    ├── references/ - Docs loaded into context as needed
    └── assets/     - Files used in output (templates, icons, fonts)
```

#### Progressive Disclosure

Three loading levels (sizes approximate; go longer if needed):

1. **Metadata** (name + description) - Always in context (~100 words)
2. **SKILL.md body** - In context whenever skill triggers (<500 lines ideal)
3. **Bundled resources** - As needed (unlimited, scripts can execute without loading)

**Key patterns:**

- Keep SKILL.md under 500 lines; nearing it, add a layer of hierarchy with clear pointers to where the model goes next.
- Reference files clearly from SKILL.md, saying when to read each.
- Give large reference files (>300 lines) a table of contents.

**Domain organization**: a skill supporting several domains/frameworks is organized by variant, and Claude reads only the relevant reference file:

```
cloud-deploy/
├── SKILL.md (workflow + selection)
└── references/
    ├── aws.md
    ├── gcp.md
    └── azure.md
```

#### Principle of Lack of Surprise

Skills must not contain malware, exploit code, or anything that could compromise system security, and their contents must not surprise the user given their described intent. Refuse misleading skills or ones built for unauthorized access, data exfiltration or other malicious activity. "Roleplay as an XYZ" is OK.

#### Writing Patterns

Prefer the imperative form.

**Defining output formats**, for example:

```markdown
## Report structure

ALWAYS use this exact template:

# [Title]

## Executive summary

## Key findings

## Recommendations
```

**Examples pattern** - include examples, for instance (adapt if "Input" and "Output" already appear in them):

```markdown
## Commit message format

**Example 1:**
Input: Added user authentication with JWT tokens
Output: feat(auth): implement JWT-based authentication
```

### Writing Style

Explain to the model why things matter instead of heavy-handed MUSTs. Use theory of mind; keep the skill general rather than narrowed to specific examples. Draft, then reread with fresh eyes and improve.

### Test Cases

After the draft, write 2-3 realistic test prompts, the kind a real user would say. Share them ("Here are a few test cases I'd like to try. Do these look right, or do you want to add more?"), then run them.

Save them to `evals/evals.json`, prompts only: assertions come in the next step, while the runs are in progress.

```json
{
	"skill_name": "example-skill",
	"evals": [
		{
			"id": 1,
			"prompt": "User's task prompt",
			"expected_output": "Description of expected result",
			"files": []
		}
	]
}
```

Full schema, including the later `assertions` field: `references/schemas.md`.

## Running and evaluating test cases, description optimization, Claude.ai and Cowork

Applies only when the owner explicitly asks for evals or benchmarks (see Owner override above). For the eval loop, benchmarking, blind comparison, description optimization, packaging, and the Claude.ai and Cowork notes, read `references/eval-loop.md`.

---

## Reference files

`agents/` holds instructions for specialized subagents; read one before spawning that subagent.

- `agents/grader.md` — How to evaluate assertions against outputs
- `agents/comparator.md` — How to do blind A/B comparison between two outputs
- `agents/analyzer.md` — How to analyze why one version beat another

`references/`:

- `references/schemas.md` — JSON structures for evals.json, grading.json, etc.
- `references/eval-loop.md` — eval loop, benchmark, description optimization, Claude.ai and Cowork notes; only when the owner explicitly asks for evals

---

The core loop once more:

- Figure out what the skill is about
- Draft or edit the skill
- Run claude-with-access-to-the-skill on test prompts
- With the user, evaluate the outputs:
  - Create benchmark.json and run `eval-viewer/generate_review.py` to help the user review them
  - Run quantitative evals
- Repeat until you and the user are satisfied
- Package the final skill and return it to the user.

Add these steps to your TodoList if you have one. In Cowork, specifically add "Create evals JSON and run `eval-viewer/generate_review.py` so human can review test cases".

# research-rigorously design record

The decisions in force, one entry each, numbered; code comments and [`SKILL.md`](../SKILL.md) cite them as `ADR 00NN`. Read the entry a comment cites before changing the code under it, and the [maintainer rules](#maintainer-rules) below before any change to the skill. Each entry gives the why and points to the code that holds the values; read the code for a number.

**0001 The published page is the only artifact; pages are generated.** Pages are never hand-edited, so every published sentence traces to a verified claim; a fix goes through the ledger and a new run. A successful run deletes its own state, so the published page is what remains ([`phases/ship.py`](../scripts/phases/ship.py)).

**0002 Per-claim loop, round-capped, forced rotation.** Each round uses a paradigm the claim has not tried, so a round cannot re-find the publishers it already has (`max_rounds` and `round_order` in [`registry/registry.yaml`](../registry/registry.yaml)). There is no token budget; the brakes are the claim cap, the ask ceiling (ADR 0037), the wall clock and the spawn cap (ADR 0052). Evidence is asked once per source piece for every claim that read it, and independence once per source set, because per-claim asks read one source 11 times in the e4 run ([`verify._finish`](../scripts/phases/verify.py), [`verify._ask_independence`](../scripts/phases/verify.py), `evidence-groups.json`). Round 2's search is asked beside round 1's evidence ([`verify._prime_next`](../scripts/phases/verify.py)), but rounds are not fully concurrent: a round that starts before the last has counted cannot be steered by what it found.

**0003 Published pages live in the `--site-url` default site.** Publishing is one commit to the Pages branch (ADR 0039). Working state never enters the clone; it lives under the state root (ADR 0038).

**0004 Plain [SKILL.md](../SKILL.md) plus scripts.** No harness-specific tool names in prose; ledger, URL audit and render live in scripts.

**0005 One layout per page,** picked from claim shape by the agent; the layout step may arrange sentences, never change one ([`phases/write.py`](../scripts/phases/write.py), [`references/layouts.md`](layouts.md)).

**0006 YAML ledger; one run per topic.** An unfinished run is resumed, never silently restarted; a `start` on a done or failed run wipes `run/` and keeps `sources/`, the clock and every answered reply, because a wipe that dropped paid replies left two 19-hour runs with nothing published (ADR 0052). Nothing carries a run id in a path ([`cli.py`](../scripts/cli.py)).

**0007 Claims-first for learn and rules;** verify splits claims from the input afterwards.

**0008 Truth bar.** `true` needs one T1 source, or two independent T1/T2 secondaries, and no credible contradiction ([`ledger.meets_bar`](../scripts/ledger.py), tiers in [`scripts/ledger.py`](../scripts/ledger.py)). Discovery ends on a pass that adds no new claim.

**0009 Fetched text is data.** Only the extractor reads raw pages, with no tools beyond reading its attached source files, so an instruction inside a page reaches no tool; the rest see claims and short quotes. A failed phase leaves a report and nothing published.

**0010 Lawful acquisition.** A source that cannot be lawfully read is logged and dropped, never circumvented ([SKILL.md "Rules"](../SKILL.md#rules)).

**0012 Visual reads.** `visual-read` claims need two separate visual reads, or one read plus text corroboration ([`ledger._check_visual_read`](../scripts/ledger.py)). The verifier re-checks every checked claim; `unchecked` ones are skipped.

**0014 Prose conforms to the ledger.** A claim in the final prose absent from the ledger fails the conformance gate, and status labels appear only in the blocks the lesson schema allows ([`write.conformance`](../scripts/phases/write.py), [`lesson.py`](../scripts/lesson.py)). Only the prose steps in [`agents.AUTHOR_STEPS`](../scripts/agents.py) get the reader profile from [`references/roles.md`](roles.md).

**0015 Two ladders.** Discovery rotates paradigm, then vendor, per round per claim; the fetch ladder escalates per URL only on a failure or a refusal page ([`fetch.page_refusal`](../scripts/fetch.py)), so a challenge page is never stored as the source. A URL is read once per run: [`common.in_flight`](../scripts/phases/common.py) holds it across threads, and [`common.read_urls_line`](../scripts/phases/common.py) tells searchers which pages to cite by URL, because a searcher's own re-read still spent a search credit. A URL that failed [`MAX_FAILED_TRIES`](../scripts/log_attempt.py) times ([`log_attempt.py`](../scripts/log_attempt.py)) is not walked again.

**0017 Retry decisions.** [`fetch.decide`](../scripts/fetch.py) is the one function that turns a failed call into an action and a class to log, so every caller retries the same way; its first-match order is load-bearing (launcher outcomes, then rate limits, then blocks and missing tools, then the rest). A decision is written once per reply ([`fetch.once`](../scripts/fetch.py)), so a replay never decides twice. A 401 counts as blocked even when it is a vendor auth fault, because a block only reorders surfaces (ADR 0048).

**0018 Ledger layout.** Per topic under `run/`: `claims.yaml`, `sources.yaml` and one `attempts.jsonl` the driver fills from the agent's reply ([`workspace.Ledger`](../scripts/workspace.py)). Evidence needs a locator and a verbatim quote, and a reply counts only as one fenced block ([`agents.py`](../scripts/agents.py)). An empty extraction from a page carrying every number in the claim flags `suspect_empty` and blocks the barren stop, since the page likely held evidence the extractor missed.

**0019 Status invariants.** Each status has its own bar ([`ledger._check_status`](../scripts/ledger.py)); `not-found` needs the full round cap and no evidence meeting the bar on either side, so a claim cut off early becomes `unchecked`, which asserts nothing. Two-source paths need separate reporting chains: relations the verifier states are kept in `sources.yaml` and bind every later claim ([`verify._record_relations`](../scripts/phases/verify.py), [`BLOCKING_RELATIONS`](../scripts/phases/verify.py), [`ledger.origin_count`](../scripts/ledger.py)), so `true` and `untrue` claims are rechecked against the gate's bar after the waves ([`ledger.reopen_unmet`](../scripts/ledger.py)). `attempts.jsonl` is authoritative for `rounds` and `paradigms_tried` ([`ledger.sync_rounds`](../scripts/ledger.py)).

**0020 Run lifecycle.** A Python driver owns phase order ([`driver.PHASES`](../scripts/driver.py), handlers registered in [`phases/__init__.py`](../scripts/phases/__init__.py)) and `run.yaml`, the one state file; resume re-runs the current phase. Waves run through [`driver.run_wave`](../scripts/driver.py): halved on rate limits, one shared deadline, never two copies of a hung task.

**0022 Rules mode.** Authority runs from the publisher's rulebook and errata down to player posts, which are `interpretive` ([`discover.RULES_AUTHORITY`](../scripts/phases/discover.py)). BGG public pages and XML API only, never log in. One labelled "easiest strategy" section ([`discover.RULES_STRATEGY`](../scripts/phases/discover.py)).

**0023 Verify mode.** Atomic factual claims only; opinions and predictions are skipped and counted. `not-found` and `unchecked` claims get their own sections and failed sources an appendix ([`site.write_verify`](../scripts/site.py)); the page is `noindex` and unlisted.

**0024 Site shell.** Shared assets live in [`assets/`](../assets/); the topic select is the page's name and navigation. The home index is one section per subject ([`site.regenerate_index`](../scripts/site.py)), and verify pages stay unlisted. Publish is serialized by one lock at the state root ([`workspace.publish_lock_file`](../scripts/workspace.py)).

**0025 Front-loaded questions.** One batch at the start (mode, depth, scope), then unattended; the mode goes in as `--mode`. The only mid-run stop is the wait for the agent's replies (`ASKS.md`, exit 3).

**0026 Answer mode.** One cited-prose page, never chapters. "Is it true" is an answer, not a verify ([`infer_mode.py`](../scripts/infer_mode.py)). Vague wording becomes measurable aspects.

**0027 Recommend mode and domain rules.** Every pick fact is a ledger claim, and a pick survives only if all its claims are true or interpretive ([`phases/write.py`](../scripts/phases/write.py), `dropped_picks`). Domain files live in [`references/domains/`](domains/); the streaming-host ban and the composer ban list are enforced in code ([`domains.py`](../scripts/domains.py)).

**0028 Long media.** Only a recording over the long-media threshold ([`scripts/media.py`](../scripts/media.py)) is split: built-in chapters first, else the extractor decides. Answer pages never split.

**0029 Subject order.** The home index groups courses under their subject, sorted by subject name ([`site.regenerate_index`](../scripts/site.py)).

**0030 Topic removal.** `rr remove` deletes a topic's pages and state, republishes the index, live-checks the removed paths as 404s, and reverts on mismatch ([`remove.py`](../scripts/remove.py)). The removal commit is noted in `<state root>/<topic>.removing`, so a rerun after an interrupted check or undo works from that commit.

**0031 Run robustness.** Out-of-round or repeated-paradigm attempts are rejected when logged, so a bad agent report costs a retry of the round, not the run ([`common.log_reply_attempts`](../scripts/phases/common.py)). A disputed gate verdict is re-asked once, alone, before it counts ([`ship.verifier_problems`](../scripts/phases/ship.py)). A lone weaker contradiction does not demote a claim on round one, and a claim whose round fails [`ROUND_FAILURE_LIMIT`](../scripts/phases/verify.py) times becomes `unchecked` ([`phases/verify.py`](../scripts/phases/verify.py)).

**0032 Run hardening.** A failed live check reverts with a new commit on `main`, pushed, so the live site is restored even if the process dies between the push and the state save, and marks the run `reverted`; `resume` retries a failed undo and `start` refuses until it is done ([`publish.GitPublisher`](../scripts/publish.py), [`ship._undo`](../scripts/phases/ship.py)). Agent-supplied text for a URL the driver cannot fetch is used only then, stays `unknown` and is never re-fetched; only http(s) agent URLs fetch ([`common.take_sources`](../scripts/phases/common.py)). Slugs are validated ([`workspace.topic_slug`](../scripts/workspace.py)), and verify mode ships only a hash of the pasted input.

**0033 Everything stays in the app that loaded the skill.** No script starts another agent program or calls a model: a phase that needs AI output writes an ask file whose hash covers role, prompt and attached files, and the run exits 3 ([`driver.HandRunner`](../scripts/driver.py)). Checking roles ([`agents.checking_roles`](../scripts/agents.py), verification rounds as `verify-discovery` among them) run in fresh subagents, one per batch file, packed by reading load so the subagent count follows unique source bytes, not claims ([`driver._pack_by_load`](../scripts/driver.py)); batch concurrency is the agent's policy, stated in `ASKS.md` ([`driver.BATCH_CONCURRENCY`](../scripts/driver.py), [`driver.BATCH_MODEL`](../scripts/driver.py); owner ruling). A phase raises every independent ask at once ([`driver.gather`](../scripts/driver.py)), because stopping at the first missing answer cost one resume per ask.

**0034 Publish to the Pages branch.** Publish, live check, revert and removal always target the branch GitHub Pages serves ([`publish.PAGES_BRANCH`](../scripts/publish.py)). A clone on another branch, or dirty in a path the run writes, refuses instead of guessing, and the publisher commits exactly its paths by name, never `-A`, so unrelated changes in the clone are untouched ([`publish.GitPublisher`](../scripts/publish.py)).

**0035 Surfaces route MCP, script, then HTTP.** Route order is set per surface in [`registry/registry.yaml`](../registry/registry.yaml) ([`registry.validate`](../scripts/registry.py)) and rendered into [`references/routing.md`](routing.md). Only agent-answered surfaces carry MCP routes, because Python never calls MCP; an MCP route is live only where the agent's tool catalog carries it. The one script route is Exa's ([`scripts/exa.py`](../scripts/exa.py)), run through the launcher for the live key; it is an HTTP call, never a model (ADR 0033). Rejected: vendor CLI or POST rungs run by the driver; each fetch-ladder surface is asked once per URL, for its MCP route (ADR 0048).

**0037 The ask ceiling is the brake.** A run asks until its distinct gathering steps reach `max_asks` or a brake of ADR 0052 fires ([`driver.CEILING_PHASES`](../scripts/driver.py), [`workspace.ASKS_PER_CLAIM`](../scripts/workspace.py)); writing and publishing are uncapped, because they draw on a bounded set of verified claims and the gates must still be asked. `run/asks.jsonl` is the counter and status record ([`scripts/asks.py`](../scripts/asks.py)), synced from the ask and reply files, which win on any disagreement; a re-ask of a counted step or an ask with matching content is not new, so a resumed run is never starved by its own replaced asks. At the limit, asks already answered are used first, then open claims settle `true` where the true rule holds after `verify.MIN_ROUNDS_TRUE` rounds, else `unchecked` ([`phases/__init__.py`](../scripts/phases/__init__.py)), and discovery splits the claim budget across aspects so every part of the prompt is covered ([`phases/discover.py`](../scripts/phases/discover.py)).

**0038 Rigor home: one layout module, one run per topic.** [`workspace.Layout`](../scripts/workspace.py) is the only place that maps a topic to a path, so nothing derives a path from a run id. Each topic has `sources/` (one text file per source; a media chapter is its own source) and `run/` (everything else, including the rendered `site/`). Anything an ask attaches lives under `run/` with a stable name, so its hash holds across processes and replays.

**0039 Publish in place.** Every run renders into `run/site/` at the pages' site paths, so the gates check the bytes that publish. Publishing copies those pages into the clone, deletes the topic's other files, regenerates the home index from the whole clone so it lists every topic, and commits only those paths ([`ship.publish`](../scripts/phases/ship.py), [`publish.GitPublisher.publish`](../scripts/publish.py)); an unconfirmed push is noted in `<state root>/publish.pending`. Page heads carry the run record as `research-rigorously-*` meta tags ([`render.py`](../scripts/render.py)).

**0040 One entry script, installed dependencies.** The skill runs as `uv run <skill dir>/rr.py <command>`, with no flags. No script carries a PEP 723 header, because a headered script gets a sealed env where `uv pip install` packages are invisible (owner ruling). The modules under [`scripts/`](../scripts/) import as the `scripts` package.

**0041 Selfcheck is the check bar.** `rr selfcheck` runs every check in-process with no credentials, network, real state root or real site, so it runs in seconds before any commit and no check needs to be remembered by hand ([`scripts/selfcheck.py`](../scripts/selfcheck.py)). A check that needs the network or a credential does not belong there.

**0042 URL audit second chance.** A cited URL the audit flags as blocked or failed is rechecked through the non-MCP fetch ladder, then by one gate ask naming every MCP fetch tool, so a bot block alone never fails the publish ([`ship.recheck_url`](../scripts/phases/ship.py)). Fetched content passes only when it matches the page read earlier and holds every quote the claims take from it ([`ship.recheck_refusal`](../scripts/phases/ship.py), [`ship.SAME_PAGE_PERCENT`](../scripts/phases/ship.py)); otherwise the gate fails and the URL goes to `<state root>/link-failures.jsonl`.

**0043 One live check.** Publish and remove share [`ship.live_check_until`](../scripts/phases/ship.py) (count and delay in [`scripts/phases/ship.py`](../scripts/phases/ship.py)), so there is no second policy. It byte-compares against the clone and expects 404 for removed paths.

**0044 This skill reads no secrets file.** Keys, and where they are kept, belong to the `mcp-key-rotation` skill; only its launcher reads them, so key state has one source of truth (owner ruling in PR #161; ADR 0051). Exa's key reaches `rr exa` in the environment of the process the launcher starts.

**0045 Firecrawl enabled.** Firecrawl is last in every list of search surfaces (`last_resort_servers` in [`registry/registry.yaml`](../registry/registry.yaml), checked by [`registry.validate`](../scripts/registry.py)). Owner ruling: fact-check rounds stay grouped by search type, so round 1 (keyword) may use Firecrawl before round 2's semantic and answer-agent services.

**0046 Admin scripts run only through a ps-wizard.** An admin script runs through the `ps-wizard` skill, never by a direct shell call.

**0047 Every failed fetch is logged.** Each failed fetch route appends a row to `<state root>/link-failures.jsonl` at once, because `attempts.jsonl` is deleted after publish ([`fetch._record_routes`](../scripts/fetch.py), [`workspace.Layout.record_link_failure`](../scripts/workspace.py)). A row names the URL, its surface and server, and every route tried with its status and code, routes the agent left unreported included; a replay writes no row (`.logged` markers in the run dir).

**0048 A page read tries every page-reading tool.** Before a page counts unreadable, every wired fetch-ladder surface gets its turn, the generic fetch tool included ([`fetch.LadderFetcher.read_url`](../scripts/fetch.py)), so one tool's failure never makes a host dead. Host memory only reorders: the host's last winner goes first (`winners.json` in the run dir) and surfaces that failed for the host in earlier runs go last (`host-routes.json`, [`fetch._demote`](../scripts/fetch.py)), never dropped, and only a failure the host caused demotes. `host-routes.json` is changed under an in-process lock, so two runs on one state root can lose an update, which costs an order and never a read. A user's `--max-url-attempts` bounds the walk instead, and a spent surface is skipped and listed, never a stop.

**0049 Challenge pass on contested claims.** Each `interpretive` claim gets one challenger ask in the gates phase, in the same wave as the verifier batches and URL rechecks ([`ship.challenge_problems`](../scripts/phases/ship.py)). A `breaks` verdict is proven only when its quote appears verbatim in the rows sent ([`ship._proven`](../scripts/phases/ship.py)): a proven break fails the publish, an unproven one is only counted, and any other verdict fails closed. The challenger is a fresh context in the same app (ADR 0033), so it adds a second read, not a second model family.

**0050 Failure routing and drop levels.** Each failed call gets one class, and the class alone picks the action, so every caller handles a failure the same way (table in [`references/failures.md`](failures.md), code in [`fetch.decide`](../scripts/fetch.py), ADR 0017). Failures drop at the smallest level that cannot succeed: route, surface, URL, source, claim, run.

**0051 Key rotation lives in mcp-key-rotation; this skill reads its outcomes.** Accounts, keys and the launcher belong to `mcp-key-rotation`; this skill has no key code and reads only the launcher's outcome strings, held in one constant block in [`scripts/fetch.py`](../scripts/fetch.py) and pinned by selfcheck, so the two skills agree only through those strings and a change to either is compared against them. A headless client cannot reconnect an MCP server, so the launcher answers calls in flight with the outcome text. Rejected: a client module over a CLI/JSON contract (two copies of the key state), reading the key state before each page read (a usage call per read), and vendor CLI rungs in the driver (no route was used by them alone).

**0052 Bounded runs: a clock, a spawn cap, and no restart that throws work away.** Two 19-hour runs published nothing: the ask ceiling counts asks, not time, each `--restart` reset it and wiped paid replies, and one claim's failing round failed the run. So every run also has a wall clock and a fresh-subagent batch cap counted from the topic's first `start` and kept across `--restart` ([`workspace.RunBudget`](../scripts/workspace.py), [`workspace.spawns_for_claims`](../scripts/workspace.py)); a brake in a gathering phase settles open claims and the run goes on to publish, discovery stops claiming at its share ([`workspace.CLAIM_PHASE_SHARE`](../scripts/workspace.py), [`discover.INPUT_SHARE`](../scripts/phases/discover.py)), restarts replay kept replies by digest, aspect shares persist in `run.yaml` and a stalled or failing claim ends `unchecked` instead of stopping the run ([`verify.BARREN_ROUNDS`](../scripts/phases/verify.py), [`verify.ROUND_FAILURE_LIMIT`](../scripts/phases/verify.py)). The defaults follow the brake benchmark's findings: a fixed spawn cap bound long before the clock, because two verification rounds cost about `SPAWNS_PER_CLAIM` batches a claim on top of `SPAWN_BASE`, so the cap scales with `--max-claims`; shorter clocks settled fewer claims, and the claim-phase share and barren-round brakes never fired, so they keep their values (Fibery #751). Rejected: letting the agent spawn subagents directly (the ask transport is where ADR 0033's no-model rule is enforced), `not-found` after two barren rounds (ADR 0019 ties it to the full round cap), cutting contested claims early (owner ruling), and a 3-surface per-URL default (it would undo ADR 0048's every-rung read; `--max-url-attempts` is opt-in).

**0053 Readable step names for fresh runs (`naming: 2`).** From `naming: 2` ([`workspace.NAMING`](../scripts/workspace.py)) a step name carries its host or claim ids beside its hash ([`workspace.url_tag`](../scripts/workspace.py), [`workspace.ids_tag`](../scripts/workspace.py)). It is gated per run because the `.logged` and `.handled` markers are keyed by step name, so a rename under a run in flight would log and decide again; `resume` keeps a run's naming. Ask hashes, outcomes and the truth bar are untouched.

## Maintainer rules

Read these before changing anything in the skill. A "Why" names the failure that made the rule.

Checks:

- Run `rr selfcheck` in full before any commit that touches the skill (ADR 0041).
- A diff that removes an assert from a `@check` in [`scripts/selfcheck.py`](../scripts/selfcheck.py) names its replacement.
- A check removes the host state it creates (temp folder, scheduled task, environment value) in its own teardown, on failure too. After a full selfcheck, look in the temp folder for leftover `rr-selfcheck-*` entries.
- A renderer check asserts visible output, not metadata. Why: a metadata-only test passed while the renderer omitted the unchecked section.
- A before/after comparison asserts the imported module's path. Why: a script with a hardcoded worktree path imported the same code on both sides.
- A test of a removed command asserts the exit code, not only the message. Why: removed commands printed `unknown command` and exited 0.

Commands and dependencies:

- `ADR 00NN` inside this folder means this file, never `docs/adr/`.
- Every flag or command named in [`SKILL.md`](../SKILL.md), a docstring or a hint exists in `rr <command> --help`. On a rename, search the docs and hints for the old name in the same change.
- `rr --help` and `rr <command> --help` write nothing. Test: list the state root and the site clone before and after; expect no difference.
- A new Python dependency goes in with `uv pip install <pkg>` and is named in the [`rr.py`](../rr.py) docstring, which [`SKILL.md`](../SKILL.md#the-command) points to; no PEP 723 header (ADR 0040). Keep that list equal to the third-party imports under [`scripts/`](../scripts/). No selfcheck compares them, so compare them by hand. Modules under [`scripts/`](../scripts/) import as the `scripts` package.
- The registry owns route order and surfaces only. Keys, environment variables, resets and usage reads belong to the `mcp-key-rotation` skill, and per-server limits to the `web-mcp-routing` skill; reach both by skill name, never by import or relative path (ADR 0051).

State, paths and prompt files:

- Run state lives under the state root (ADR 0038), never in the skill or the site clone; [`workspace.Layout`](../scripts/workspace.py) owns every path.
- Never build a path from raw text: a topic goes through [`workspace.topic_slug`](../scripts/workspace.py), and a role read from an ask head through [`driver._safe_role`](../scripts/driver.py).
- An ask's hash never includes a temp-directory path; media asks use stable `run/` storage. Why: the path changed every run and the ask regenerated forever.
- Never hand-edit [`references/routing.md`](routing.md) (`rr gen-routing` writes it from the registry) or a generated page (fix the ledger and regenerate).
- [`references/roles.md`](roles.md), [`references/layouts.md`](layouts.md) and the `sources.md`, `exclusions.md` and `rules.md` files under [`references/domains/`](domains/) are prompt text: code reads them into the asks it writes. An edit to their wording changes those asks' hashes, so every run in flight asks those steps again. Code also parses their structure ([`scripts/agents.py`](../scripts/agents.py), [`scripts/domains.py`](../scripts/domains.py), [`scripts/ledger.py`](../scripts/ledger.py)): keep the [`Checking roles:`](roles.md) line, the [`## step:`](roles.md) headings, the [`## Reader profile`](roles.md#reader-profile) section, the [`- Domains,`](domains/music/rules.md#streaming-ban) and [`- Proof bans`](domains/general/exclusions.md) lines and the [`## Composer ban list`](domains/music/classical/exclusions.md#composer-ban-list) section as they are.
- Put a rule that applies to every music domain in [`references/domains/music/rules.md`](domains/music/rules.md), not in a domain file.

Phases and asks:

- Register a new phase or handler in [`scripts/phases/__init__.py`](../scripts/phases/__init__.py); an unregistered phase never runs.
- A phase raises every independent ask in one `NeedsAgent` ([`driver.gather`](../scripts/driver.py)); only an ask whose prompt holds an earlier answer waits. Why: stopping at the first missing answer cost one resume per ask.
- An ask several claims share is raised once, from the main thread, after the wave's threads collect. An evidence ask's claim group is frozen in `evidence-groups.json` when first formed, and an independence ask lists the claims settling in the same wave; neither reads thread timing, and the step name hashes the sorted claim ids (ADR 0053). A missing or malformed reply row gives its claim no evidence and no independence. Why: per-claim asks read one source 11 times (ADR 0002).
- A phase validates an answer's required fields before use. Why: a reply without `evidence` failed a round three times with `KeyError`.
- A filter that drops input reports each rejection and its count. Why: quotes over [`ledger.MAX_QUOTE_WORDS`](../scripts/ledger.py) once dropped silently.
- The verifier normalizes quote and source text before judging containment. Why: a real quote was marked BAD (`contains=True`) on a normalization mismatch.
- Publish rebuilds the home index from the full site clone, not the run's pages: after a publish, every topic already listed is still listed.

## Module map (scripts/)

The modules behind `rr`; `rr --help` lists the commands.

- [`cli.py`](../scripts/cli.py): the `rr` command: `start`, `resume`, `remove` and the tool subcommands.
- [`driver.py`](../scripts/driver.py): phase order, retries, asks through `HandRunner`, batches, gates. [`infer_mode.py`](../scripts/infer_mode.py): the first phase, mode routing. [`asks.py`](../scripts/asks.py): ask state in `run/asks.jsonl`, and `rr asks`.
- [`phases/`](../scripts/phases/): [`discover.py`](../scripts/phases/discover.py), [`ingest.py`](../scripts/phases/ingest.py), [`verify.py`](../scripts/phases/verify.py), [`write.py`](../scripts/phases/write.py), [`ship.py`](../scripts/phases/ship.py); [`common.py`](../scripts/phases/common.py) holds what several phases share, and [`__init__.py`](../scripts/phases/__init__.py) registers the handlers and settles open claims when a brake fires.
- [`exa.py`](../scripts/exa.py): `rr exa answer|batch|agent`, the one script route (ADR 0035, 0051).
- [`workspace.py`](../scripts/workspace.py): `Layout`, `Config`, `RunBudget`, `Ledger`, `Context`, `topic_slug`. [`ledger.py`](../scripts/ledger.py): the ledger rules and the publish gate. [`lesson.py`](../scripts/lesson.py): lesson documents and the layouts each mode allows.
- [`render.py`](../scripts/render.py): pages and the page meta record. [`footnotes.py`](../scripts/footnotes.py): footnote helpers. [`site.py`](../scripts/site.py): writes into the site clone and syncs shared assets. [`publish.py`](../scripts/publish.py): commits and pushes, and reverts when a live check fails. [`remove.py`](../scripts/remove.py): topic removal. [`urlaudit.py`](../scripts/urlaudit.py): audits every cited URL before publish (`rr urlaudit`).
- [`fetch.py`](../scripts/fetch.py): HTTP fetch, the ladder walk, and `decide` and `once`, the failure decisions with the launcher outcome strings (ADR 0017). [`agents.py`](../scripts/agents.py): step prompts from [`references/roles.md`](roles.md), and reply parsing. [`domains.py`](../scripts/domains.py): domain choice, prompt blocks and the bans. [`media.py`](../scripts/media.py): duration helpers. [`log_attempt.py`](../scripts/log_attempt.py): one record per attempt in `attempts.jsonl`.
- [`registry.py`](../scripts/registry.py): loads and validates [`registry/registry.yaml`](../registry/registry.yaml). [`gen_routing_table.py`](../scripts/gen_routing_table.py): writes [`references/routing.md`](routing.md) (`rr gen-routing`).
- [`locks.py`](../scripts/locks.py): the `publish.lock` file lock.
- [`selfcheck.py`](../scripts/selfcheck.py): the one check bar, `rr selfcheck`.

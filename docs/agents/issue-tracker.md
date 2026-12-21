# Issue tracker: Fibery

Issues and specs for this repo live in Fibery, not GitHub Issues. They are `Dev/Issue` rows in the `Dev` space of the `lord-lance` workspace, under the Skills repo's topic Projects. Use the Fibery MCP tools for every operation. GitHub Issues are migrated and closed: never create or read issues with `gh issue`.

## Where issues go

- **Database**: `Dev/Issue`. Its `Dev/Project` relation is required.
- **Project**: one of the Skills repo's topic Projects (`Dev/Repo` row "Skills"): Agent Workflow and Process, Media Libraries, Music, Research and Lookup, Software Development, Repository Maintenance, Agent Runtime And Guards, or OpenCode Memory And Process Prune. Pick the topic that fits. A Project is a topic inside the repo and is never named after the repo; create a new topic Project only when no listed one fits, and link it to the Skills repo.
- **Issue number**: `fibery/public-id`, written `#<n>` (for example `Fibery #675`). Link form: `https://lord-lance.fibery.io/Dev/Issue/<n>`.

## Conventions

- **Create an issue**: `create_entities` on `Dev/Issue` with `Dev/Name`, `Dev/Project` and the body in `Dev/Description`.
- **Read an issue**: `query` on `Dev/Issue`, filtered on `fibery/public-id`, selecting `Dev/Name`, `workflow/state`, `Dev/Labels`, `Dev/Project`, `Dev/Parent Issue`, `Dev/Blocked By`; read the description with `read_document`, and read the issue's comments.
- **List issues**: `query` on `Dev/Issue`, filtered by Project (`Dev/Project` → `Dev/Repo` = Skills), `workflow/state` and `Dev/Labels`. Page with `q/limit` and `q/offset`.
- **Never rewrite `Dev/Description`** once an issue exists. Records (triage notes, progress, done-checks, the reason for a close) go on the issue as comments.
- **Sub-issues**: set the child's `Dev/Parent Issue`; the parent lists it under `Dev/Sub-Issues`.
- **Blocking**: the `Dev/Blocked By` / `Dev/Blocking` relations. A ticket is unblocked when every `Dev/Blocked By` issue is in a Finished state (Done, Duplicate or Canceled).
- **Labels**: the `Dev/Labels` multi-select. Apply or remove with `update_entities`. Use only options that exist; the triage, category and wayfinder labels are already defined (see `docs/agents/triage-labels.md`).
- **States** (`workflow/state`): Todo (default), In Progress, In Review, then one Finished state: Done, Duplicate or Canceled.
- **Close**: comment with the explanation first, then set the state to Done, Duplicate or Canceled. A `wontfix` issue gets the `wontfix` label and the Canceled state.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs on Bearmancer/skills as feature requests; the triage skill reads this flag.)_

Pull requests stay on GitHub (`gh api`), and a PR that does tracked work names its Fibery issue (`Fibery #<n>`) in its description.

## When a skill says "publish to the issue tracker"

Create a `Dev/Issue` row under the right Skills topic Project.

## When a skill says "fetch the relevant ticket"

Read it as in **Read an issue** above.

## Wayfinding operations

Used by the wayfinder skill. The **map** is one issue with **child** issues as tickets.

- **Map**: one `Dev/Issue` labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body in `Dev/Description` when it is created.
- **Child ticket**: a `Dev/Issue` whose `Dev/Parent Issue` is the map, labelled `wayfinder:<type>` (`research`, `prototype`, `grilling` or `task`).
- **Blocking**: see **Blocking** under Conventions.
- **Frontier query**: the map's sub-issues in the Todo state with no `Dev/Blocked By` issue outside a Finished state, in `fibery/rank` order; the first wins.
- **Claim**: set the ticket's state to In Progress, the session's first write. `Dev/Issue` has no assignee field.
- **Resolve**: comment with the answer, set the state to Done, then add a pointer (gist + `Fibery #<n>`) to the map as a comment under a "Decisions so far" heading. Do not rewrite the map's `Dev/Description`.

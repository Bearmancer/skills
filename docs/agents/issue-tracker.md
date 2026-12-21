# Issue tracker: Fibery

Issues and specs for this repo are `Dev/Issue` rows in the `Dev` space of the `lord-lance` Fibery workspace, under one of the Skills repo's topic Projects. Use the Fibery MCP tools. GitHub Issues are retired for this repo: never create or read issues with `gh issue`.

## Where issues go

- **Project** (required): a topic Project linked to the `Dev/Repo` row named Skills. Query `Dev/Project` filtered on `Dev/Repo` to see the current topics and pick the one that fits. A Project is a topic inside the repo and is never named after the repo.
- **Issue number**: `fibery/public-id`, written `Fibery #<n>`. Link: `https://lord-lance.fibery.io/Dev/Issue/<n>`.
- Read the `Dev/Issue` schema for its fields, labels and workflow states; this file does not copy them.

## Conventions

- **Create**: `create_entities` on `Dev/Issue` with a name, the Project and the body in `Dev/Description`.
- **Read / list**: `query` on `Dev/Issue`; read the description with `read_document` and the issue's comments. Page with `q/limit` and `q/offset`.
- **Records go in comments.** Triage notes, progress, done-checks and close reasons are comments on the issue. `Dev/Description` is written once, at creation, and never rewritten.
- **Sub-issues**: the child's `Dev/Parent Issue`.
- **Blocking**: `Dev/Blocked By`. A ticket is unblocked when every blocker is in a Finished-type state.
- **Labels**: `Dev/Labels`; use only existing options.
- **Close**: comment with the reason, then move to a Finished-type state: Done; Duplicate for a duplicate; Canceled for `wontfix`, which also gets the `wontfix` label.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; the triage skill reads this flag.)_

A PR that does tracked work names its issue (`Fibery #<n>`) in its description.

## When a skill says "publish to the issue tracker"

Create a `Dev/Issue` under the right topic Project.

## When a skill says "fetch the relevant ticket"

Read it as in **Read / list** above.

## Wayfinding operations

Used by the wayfinder skill. The **map** is one issue with **child** issues as tickets.

- **Map**: an issue labelled `wayfinder:map`, with the Notes / Decisions-so-far / Fog body in `Dev/Description` at creation.
- **Child ticket**: an issue whose `Dev/Parent Issue` is the map, labelled `wayfinder:<type>` (`research`, `prototype`, `grilling` or `task`).
- **Frontier query**: the map's sub-issues in the default (not started) state with no unfinished blocker, in `fibery/rank` order; the first wins.
- **Claim**: move the ticket to In Progress, the session's first write. `Dev/Issue` has no assignee.
- **Resolve**: comment with the answer, move to Done, then comment on the map with a pointer (gist + `Fibery #<n>`) under a "Decisions so far" heading.

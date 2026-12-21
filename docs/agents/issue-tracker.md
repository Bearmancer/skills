# Issue tracker: Fibery

Issues and specs for this repo are `Dev/Issue` rows in the `Dev` space of the `lord-lance` Fibery workspace. Use the Fibery MCP tools. GitHub Issues are retired for this repo: never create or read issues with `gh issue`.

## Where issues go

- **Project**: a topic Project of the `Dev/Repo` row named Skills; query `Dev/Project` filtered on `Dev/Repo` to pick one.
- **Issue number**: `fibery/public-id`, written `Fibery #<n>`.
- Read the `Dev/Issue` schema for its fields, labels and workflow states.

## Conventions

- **Create**: `create_entities` on `Dev/Issue` with a name, the Project and the body in `Dev/Description`.
- **Read / list**: `query` on `Dev/Issue`; read the description with `read_document`.
- **Comment**: `add_comment` on the issue. Read comments with a `comments/comments` sub-query.
- **Sub-issues**: the child's `Dev/Parent Issue`.
- **Blocking**: `Dev/Blocked By`. A ticket is unblocked when every blocker is in a Finished-type state.
- **Close**: comment with the reason, then move to a Finished-type state: Done; Duplicate for a duplicate; Canceled for `wontfix`, which also gets the `wontfix` label.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; the triage skill reads this flag.)_

A PR that does tracked work names its issue (`Fibery #<n>`) in its description. A merged PR does not close the issue; close it as in **Close**.

## When a skill says "publish to the issue tracker"

Create a `Dev/Issue` under the right topic Project.

## When a skill says "fetch the relevant ticket"

Read it as in **Read / list** above, with its comments.

## Wayfinding operations

Used by the wayfinder skill. The **map** is one issue with **child** issues as tickets.

- **Map**: an issue labelled `wayfinder:map`, with the wayfinder skill's map body in `Dev/Description` at creation.
- **Child ticket**: an issue whose `Dev/Parent Issue` is the map, labelled `wayfinder:<type>` (`research`, `prototype`, `grilling` or `task`).
- **Frontier query**: the map's sub-issues in the default (not started) state with no unfinished blocker, in `fibery/rank` order; the first wins.
- **Claim**: move the ticket to In Progress, the session's first write. `Dev/Issue` has no assignee.
- **Resolve**: comment with the answer, move to Done, then comment on the map with a pointer (gist + `Fibery #<n>`) under a "Decisions so far" heading.
- **Map updates**: record fog that has become specific enough to ticket, and out-of-scope rulings, as map comments under "Not yet specified" and "Out of scope" headings. Close an out-of-scope ticket as Canceled.

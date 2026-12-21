# Issue tracker: Fibery

Issues, specs and plans are `Dev/Issue` rows in the `lord-lance` Fibery workspace, under a topic Project of the `Dev/Repo` row named Skills. Use the Fibery MCP tools; never `gh issue`. Field, label and state names: `get_databases ["Dev/Issue"]`.

## Calls

- **Pick a Project**: `query {"q/from":"Dev/Project","q/select":{"id":"fibery/id","name":"Dev/Name"},"q/where":["q/equals-ignoring-case?",["Dev/Repo","Dev/Name"],"Skills"]}`
- **Create**: `create_entities "Dev/Issue" [{"Dev/Name":"…","Dev/Project":"<project id>","Dev/Description":"<markdown>"}]`
- **Read**: `query {"q/from":"Dev/Issue","q/select":{…},"q/where":["=",["fibery/public-id"],"<n>"]}`, then `read_document <Dev/Description secret>`
- **Comment**: `add_comment "Dev/Issue" <fibery/id> "<markdown>"`; read with a `comments/comments` sub-query
- **Labels / state**: `update_entities "Dev/Issue" [{"fibery/id":"…","Dev/Labels":{"add":["…"],"remove":["…"]},"workflow/state":"…"}]`
- **Sub-issue**: set the child's `"Dev/Parent Issue":"<parent id>"`
- **Block**: `update_entities "Dev/Issue" [{"fibery/id":"<child>","Dev/Blocked By":{"add":["<blocker id>"]}}]`; unblocked when every blocker is in a Finished-type state
- **Rewrite the body**: document tools on the `Dev/Description` secret; the body is the current spec, rewritten in place, and records go in comments
- **Close**: comment the reason, then state Done, Duplicate, or Canceled plus the `wontfix` label

Refer to an issue as `Fibery #<fibery/public-id>`.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; the triage skill reads this flag.)_

A PR names its issue (`Fibery #<n>`); merging does not close it.

## When a skill says "publish to the issue tracker"

**Create**.

## When a skill says "fetch the relevant ticket"

**Read**, with its comments.

## Wayfinding operations

- **Map**: an issue labelled `wayfinder:map`; the wayfinder skill's map body is its `Dev/Description`.
- **Child ticket**: an issue with `"Dev/Parent Issue":"<map id>"`, labelled `wayfinder:<type>`.
- **Frontier**: the map's sub-issues in the default state with no unfinished blocker, in `fibery/rank` order; the first wins.
- **Claim**: state In Progress, the first write (no assignee field).
- **Resolve**: comment the answer, state Done, then rewrite the map body's "Decisions so far" with a pointer (gist + `Fibery #<n>`).

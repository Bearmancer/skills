# Issue tracker: Fibery

Issues, specs and plans are `Dev/Issue` rows in the `lord-lance` Fibery workspace. Use the Fibery MCP tools; never `gh issue`. Field, label and state names, and the body and naming rules: `get_databases ["Dev/Issue","Dev/Project"]`.

## Calls

- **Pick a Project**: `query {"q/from":"Dev/Project","q/select":{"id":"fibery/id","name":"Dev/Name"},"q/where":["q/and",["q/equals-ignoring-case?",["Dev/Repo","Dev/Name"],"Skills"],["q/not-in",["Dev/Status","enum/name"],["Completed","Canceled"]]]}`
- **Create**: `create_entities "Dev/Issue" [{"Dev/Name":"…","Dev/Project":"<project id>","Dev/Description":"<markdown>","Dev/Labels":["…"]}]`
- **Read**: `query {"q/from":"Dev/Issue","q/select":{"id":"fibery/id","name":"Dev/Name","state":["workflow/state","enum/name"],"labels":{"q/from":"Dev/Labels","q/select":{"l":"enum/name"},"q/limit":20},"secret":["Dev/Description","Collaboration~Documents/secret"],"comments":{"q/from":"comments/comments","q/select":{"secret":"comment/document-secret","at":"fibery/creation-date"},"q/limit":50}},"q/where":["=",["fibery/public-id"],"<n>"]}`, then `read_document <secret>` for the body and each comment
- **List** (open issues of this repo by label, oldest first): `query {"q/from":"Dev/Issue","q/select":<Read's q/select>,"q/where":["q/and",["q/equals-ignoring-case?",["Dev/Project","Dev/Repo","Dev/Name"],"Skills"],["=",["workflow/state","workflow/Final"],false],["q/in",["Dev/Labels","enum/name"],["<label>"]]],"q/order-by":[[["fibery/creation-date"],"q/asc"]]}`; for unlabeled issues, put `["=",["q/count",["Dev/Labels","fibery/id"]],0]` in place of the label clause
- **Comment**: `add_comment "Dev/Issue" <fibery/id> "<markdown>"`
- **Labels / state**: `update_entities "Dev/Issue" [{"fibery/id":"…","Dev/Labels":{"add":["…"],"remove":["…"]},"workflow/state":"…"}]`
- **Sub-issue**: `"Dev/Parent Issue":"<parent id>"` in **Create**, or `update_entities "Dev/Issue" [{"fibery/id":"<child>","Dev/Parent Issue":"<parent id>"}]`
- **Block**: `update_entities "Dev/Issue" [{"fibery/id":"<child>","Dev/Blocked By":{"add":["<blocker id>"]}}]`; unblocked when every blocker's `["workflow/state","workflow/Final"]` is true
- **Rewrite the body**: `read_document <secret>`, then `replace_document_blocks <secret> [{"blockId":"…","content":"<markdown>"}]`
- **Close**: **Comment** the reason, then state Done; Duplicate for a duplicate; Canceled for `wontfix` (add the `wontfix` label, except on a `wayfinder:` ticket)

Refer to an issue as `Fibery #<fibery/public-id>`. A rejected enhancement (triage's `.out-of-scope/`) is a Canceled issue labelled `wontfix` and `enhancement`, with the reason in a comment. An already-implemented request is closed Done with a comment pointing to where it lives, and gets no `wontfix`. Check for a prior rejection with **List** using two `q/in` clauses, `wontfix` and `enhancement`, without the open-state clause. A repeat of a rejected request is closed Duplicate with a comment linking the Canceled issue; to reconsider one, reopen it and rewrite its body. Research findings go in issue comments, not repo files.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; the triage skill reads this flag.)_

A PR names its issue (`Fibery #<n>`); merging does not close it.

## When a skill says "publish to the issue tracker"

**Create**.

## When a skill says "fetch the relevant ticket"

**Read**.

## Wayfinding operations

- **Map**: **Create** with `"Dev/Labels":["wayfinder:map"]`; the wayfinder skill's map body is its `Dev/Description`.
- **Child ticket**: **Create** with `"Dev/Parent Issue":"<map id>"` and `"Dev/Labels":["wayfinder:<type>"]`.
- **Research ticket**: its findings are a **Comment** on the ticket, in place of a `research/<name>` branch.
- **Frontier**: `query {"q/from":"Dev/Issue","q/select":{"id":"fibery/id","name":"Dev/Name","open":{"q/from":"Dev/Blocked By","q/select":{"n":"fibery/public-id"},"q/where":["=",["workflow/state","workflow/Final"],false],"q/limit":50}},"q/where":["q/and",["q/in",["Dev/Parent Issue","fibery/id"],["<map id>"]],["q/equals-ignoring-case?",["workflow/state","enum/name"],"Todo"]],"q/order-by":[[["fibery/rank"],"q/asc"]]}`; the first row with empty `open` wins.
- **Claim**: state In Progress, the first write (no assignee field).
- **Resolve**: **Comment** the answer, state Done, then **Rewrite the body** of the map: under "Decisions so far", the ticket's title linked to its URL, then a one-line gist.
- **Out of scope**: state Canceled, then **Rewrite the body** of the map: under "Out of scope", the ticket's title linked to its URL and why.

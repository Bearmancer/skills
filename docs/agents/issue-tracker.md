# Issue tracker: Fibery

Issues, plans and specs live in Fibery, never in GitHub Issues. Read `~/.claude/fibery.md` before the first call: it holds the calls for finding, filing, updating, closing and purging, and its rules win over a skill's defaults.

- **Repo row**: `Skills`.
- **Naming an issue**: `Fibery #<public id>`. A pull request names its issue; merging does not close it.
- **"Publish to the issue tracker"** means file an issue. **"Fetch the relevant ticket"** means find it by number and read its description.
- **A rejected enhancement** (triage's `.out-of-scope/`) stays as a Canceled issue labelled `wontfix` and `enhancement`, with the reason in its description. Search those before triaging a new request; a repeat is a duplicate of the Canceled issue.

**PRs as a request surface: no.** _(The triage skill reads this flag.)_

## Wayfinding operations

- **Map**: an issue labelled `wayfinder:map`; the wayfinder skill's map body is its description.
- **Child ticket**: an issue with `Dev/Parent Issue` set to the map and the label `wayfinder:<type>`. A blocker goes in `Dev/Blocked By`.
- **Research ticket**: its findings go in its own description, in place of a `research/<name>` branch.
- **Frontier**: `query {"q/from":"Dev/Issue","q/select":{"id":"fibery/id","name":"Dev/Name","open":{"q/from":"Dev/Blocked By","q/select":{"n":"fibery/public-id"},"q/where":["=",["workflow/state","workflow/Final"],false],"q/limit":50}},"q/where":["q/and",["q/in",["Dev/Parent Issue","fibery/id"],["<map id>"]],["q/equals-ignoring-case?",["workflow/state","enum/name"],"Todo"]],"q/order-by":[[["fibery/rank"],"q/asc"]]}`; the first row with empty `open` wins.
- **Claim**: state In Progress, the first write (no assignee field).
- **Resolve**: write the answer into the ticket's description, set state Done, then add to the map's description, under "Decisions so far", the ticket's title linked to its URL and a one-line gist.
- **Out of scope**: state Canceled, then add to the map's description, under "Out of scope", the ticket's title linked to its URL and why.

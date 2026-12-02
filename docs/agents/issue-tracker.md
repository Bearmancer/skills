# Issue tracker: Fibery

Issues and specs for this repo live in Fibery, space `Dev`. This repo is the initiative **Skills** (`Dev/Initiative`); its GitHub repo is `Bearmancer/skills`. Use the Fibery MCP tools (`query`, `create_entities`, `update_entities`) for all operations.

## Model

- **Initiative** (`Dev/Initiative`) = this repo. Field `Dev/GitHub URL` holds the repo URL.
- **Project** (`Dev/Project`) = one goal, closed by one pull request. Link it to the initiative through `Dev/Initiatives`; put the closing PR URL in `Dev/PR`.
- **Issue** (`Dev/Issue`) = one tickbox-sized task inside a project. Set `Dev/Project` and `Dev/Initiative`.

## Conventions

- **Create an issue**: `create_entities` on `Dev/Issue` with `Dev/Name`, `Dev/Project`, `Dev/Initiative`, `Dev/Labels`, optional `Dev/Description` (markdown) and `Dev/Priority`.
- **Read an issue**: `query` `Dev/Issue` with a `q/where` on `fibery/public-id`, or `fetch` by id.
- **List issues**: `query` `Dev/Issue` filtered on `["Dev/Initiative","Dev/Name"] = "Skills"`, plus label or state filters.
- **Sub-issue**: set `Dev/Parent Issue`. **Blocking**: `Dev/Blocked By`.
- **Comment**: edit the issue's `Dev/Description` with the document tools; the `Dev` space has comments off.
- **Apply / remove labels**: `update_entities` with `"Dev/Labels": {"add": [...], "remove": [...]}`.
- **States** (`workflow/state`): `Todo`, `In Progress`, `In Review`, `Done`, `Canceled`, `Duplicate`.

## Closing work

Close a project with its pull request, never issue by issue. Open one PR per project, set `Dev/PR` to its URL, and when it merges mark every issue of the project `Done`. Do not close issues from individual commits.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

## When a skill says "publish to the issue tracker"

Create a `Dev/Issue` as above. Create or reuse the `Dev/Project` it belongs to first.

## When a skill says "fetch the relevant ticket"

`query` `Dev/Issue` by public id (the number in the entity URL), then read its `Dev/Description`.

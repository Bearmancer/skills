# Issue tracker: Fibery

Issues and specs for this repo live in Fibery, space `Dev`. This repo is the initiative **Skills** (`Dev/Initiative`); its GitHub repo is `Bearmancer/skills`. Use the Fibery MCP tools (`query`, `create_entities`, `update_entities`) for all operations.

## Model

- **Initiative** (`Dev/Initiative`) = this repo. Field `Dev/GitHub URL` holds the repo URL.
- **Project** (`Dev/Project`) = a persistent topic, never one per issue. Link it to the initiative through `Dev/Initiatives`; put the PR URL in `Dev/PR`.
- **Issue** (`Dev/Issue`) = one task inside a project; its sub-issues are the per-item steps. Set `Dev/Project` and `Dev/Initiative`.

## Conventions

- **Create an issue**: `create_entities` on `Dev/Issue` with `Dev/Name`, `Dev/Project`, `Dev/Initiative`, `Dev/Labels`, optional `Dev/Description` (markdown) and `Dev/Priority`.
- **Read an issue**: `query` `Dev/Issue` with a `q/where` on `fibery/public-id`, or `fetch` by id.
- **List issues**: `query` `Dev/Issue` filtered on `["Dev/Initiative","Dev/Name"] = "Skills"`, plus label or state filters.
- **Sub-issue**: set `Dev/Parent Issue`. **Blocking**: `Dev/Blocked By`.
- **Comment**: edit the issue's `Dev/Description` with the document tools; the `Dev` space has comments off.
- **Apply / remove labels**: `update_entities` with `"Dev/Labels": {"add": [...], "remove": [...]}`.
- **States** (`workflow/state`): `Todo`, `In Progress`, `In Review`, `Done`, `Canceled`, `Duplicate`.

## Closing work

A project is a persistent topic and stays open; close issues, not the project. Set `Dev/PR` to the PR URL, and when it merges mark the issues it resolves `Done`. Do not close issues from individual commits.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

## When a skill says "publish to the issue tracker"

Create a `Dev/Issue` as above. Create or reuse the `Dev/Project` it belongs to first.

## When a skill says "fetch the relevant ticket"

`query` `Dev/Issue` by public id (the number in the entity URL), then read its `Dev/Description`.

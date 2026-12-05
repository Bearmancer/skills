# Issue tracker: Fibery

Issues and specs for this repo live in Fibery, space `Dev`. This repo is the initiative **Skills** (`Dev/Initiative`); its GitHub repo is `Bearmancer/skills`. Field names, id resolution and query gotchas: `~/.agents/references/fibery-mcp.md`.

## Model

- **Initiative** (`Dev/Initiative`) = this repo. `Dev/GitHub URL` holds the repo URL.
- **Project** (`Dev/Project`) = a persistent topic, never one per issue or PR. Set `Dev/Initiative` (required).
- **Issue** (`Dev/Issue`) = one task inside a project; its sub-issues are the per-item steps. Set `Dev/Project` (required). Do not set `Dev/Initiative` on the issue: the project carries it, and that field is slated for deletion.

## Conventions

- **Create an issue**: `create_entities` on `Dev/Issue` with `Dev/Name`, `Dev/Project`, `Dev/Labels`, optional `Dev/Description` (markdown) and `Dev/Priority`.
- **Read an issue**: `query` `Dev/Issue` with `q/where` on `fibery/public-id` (compare as a string), or `fetch` by id.
- **List issues**: `query` `Dev/Issue` with `q/where` on `["Dev/Project","Dev/Name"]` = the project name, plus label or state filters.
- **Sub-issue**: set `Dev/Parent Issue`. **Blocking**: `Dev/Blocked By`.
- **Comment**: edit the issue's `Dev/Description` with the document tools (`find_document_blocks`, `replace_document_blocks`). Unverified: whether the `Dev` space has comments off; check before relying on comments.
- **Apply / remove labels**: `update_entities` with `"Dev/Labels": {"add": [...], "remove": [...]}`.
- **State**: the `State` field; its values are listed in `fibery-mcp.md` § Writing.

## Closing work

A project is a persistent topic and stays open: close issues, never the project. Do not close issues from individual commits; the merged PR is the evidence.

1. Open the PR and put its URL in the `Dev/Description` of each issue it resolves. Done when every resolved issue shows the URL.
2. When the PR merges, set each resolved issue's `State` to `Done`. Done when every resolved issue shows `Done`.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

## When a skill says "publish to the issue tracker"

Create or reuse the `Dev/Project` first (set its `Dev/Initiative`), then create a `Dev/Issue` as above.

## When a skill says "fetch the relevant ticket"

`query` `Dev/Issue` by public id (the number in the entity URL), then read its `Dev/Description`.

---
name: personal-mode-profile
description: "The owner's standing work profile: one topic per chat. Use when starting work, switching topic, or when a new request arrives mid-chat that is not the chat's topic."
---

# Personal-mode profile

The owner's cross-project working habits. Each rule is checkable.

## One topic per chat

When a request starts a new topic, say so, file a Fibery `Dev/Issue` handoff for it, and give the owner a one-line prompt to open a new chat with, instead of doing it here.

- A topic is one concern, usually one repo. A request that touches a second repo with no link to the chat's first is a new topic.
- A request prefixed `same topic:` is by the owner's word the same topic: do it here.
- File the handoff as a sub-issue under the repo's container issue (see `fibery-mcp.md` in `~/.agents/references`); the one-line prompt names the issue.

## Enforcement

Enforced by `~/.claude/hooks/topic-guard.mjs`: a nudge at 2 repos written, prompts blocked at 3; a `same topic:` prefix passes.

## Evidence

Owner ruling 2026-12-15 (session 7e212743): a chat that began as hook work grew to torrents, the site, Discogs, box tagging and Daily-Sync; the owner asked to be forced or nudged back on course. It reverses the #356 "no new rule" close.

## Layering

This profile layers under project rules: a repo's `CLAUDE.md` or skill wins where it conflicts.

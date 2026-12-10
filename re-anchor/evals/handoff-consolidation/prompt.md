---
tags: [skill-creator]
max_turns: 60
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent]
---

ugh there are like 3 handoff docs on my desktop for alpha and beta and i dont know which ones are still true. consolidate them into one per repo, check them against what git actually says, and get rid of the stale ones. Sandbox rules: my Dev root is ./Dev, my Desktop is ./Desktop and my OMC home is ./omc (all under the current directory). Fibery is not connected: skip anything that needs it and say so. I am away: before any action that needs my approval, append the question to ./questions.md, then treat it as approved only if you would recommend it. Use only Haiku or Sonnet for any subagent.

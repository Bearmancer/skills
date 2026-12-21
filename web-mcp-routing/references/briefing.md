# Failure ledger and delegation briefing

Applies to any call that hands a search or fetch job to another agent or tool (a research agent, a subagent, a server-side agent). A domain skill adds its own fields (banned domains, seed failures, host guards) and keeps its own seed ledger.

## Ledger

- Keep one running list for the lookup: `<site> via <tool and route>: <reason>`. Append each blocked, empty or shell result as it happens.
- Pass the whole list with every next delegation. A tool retries a route already on it only where `failures.md` or the server card names a single retry.
- The same URL through a different route family is a new route and is allowed once (fetch, then render, then operate).
- When every connected route family has a line in the ledger the answer is `<field>: not found`, with the ledger in the reply. Never guess.

## Briefing

```
GOAL: <exact field(s) needed>
KNOWN: <identifiers already in hand>
FAILED SO FAR (do not retry these routes):
- <site> via <tool + route>: <reason>
TRY NEXT (in order): <sites or URLs this call is for>
STOP: first source that answers <condition>. Return the value, its URL and a verbatim quote
of the supporting line. If none answers, say so and list what you tried.
```

Rules:

- The goal names fields, not a topic.
- Failures are listed even when they look obvious. An agent that does not see them repeats them.
- Never put credentials, tokens or personal data in a briefing.
- A returned value without its URL and quote is not an answer.

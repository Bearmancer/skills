# Forks

How to choose between valid paths. The tables stand in the `forks-*.md` files beside this one, one table per question, and every OMC skill is a row in at least one. Let `omc.py forks` find the table ([SKILL.md](../SKILL.md#look-things-up-in-the-installed-copy)), and read no whole file for one choice.

⛔ marks a path that needs the user's consent or answer, ⌨ one that only the user can start.

## Pick a row

1. Read "When" from top to bottom. Each names a fact that rules its neighbours out. A row that says "the default" holds when no other does.
2. Two rows hold: the one whose fact is narrower or names the higher stakes wins, such as money, auth, data, hard to undo, or "The same, and …". Between equals, take the cheapest path that still answers the question, and the easier to undo. The tables run roughly from cheap to dear: pay for more heads, more rounds or another vendor when being wrong costs more than they do.
3. "Why, and the price" says what a path buys over the rows above it, then what it costs. When that price is an install, an account, a push or somebody else's time, the user pays it: ask first.
4. The picked path is ⌨ and nobody is there to type it: take the next row that isn't, and say what gets lost.
5. Say the pick, the fact that decided it, and what would have made it another row.

Ask only when the choice spends money, sends code to another vendor, or decides something that the user will live with.

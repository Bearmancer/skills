# Charting a route

Charts a **route**: the chain of oh-my-claudecode skills that takes a task to its **destination**, and walks it. Each **leg** is one skill call; the legs that a kind of work always needs are its **spine**. The **frontier** is every leg whose needs are met. What can't be named yet is **fog**, and each finished leg clears some.

Reach is the point. A fact about the work calls for most skills, and nobody says "check the blast radius". So once the work is known, every fact is asked, and a skill joins when its fact holds.

Take the sections in order: [scout](#scout), [chart](#chart), [walk](#walk). Open each reference file at the step that names it, because an earlier step can change the work. The `omc.py` commands are under [look things up](../SKILL.md#look-things-up-in-the-installed-copy).

## Scout

Scout only when the task leaves open which of several pieces of work to take, as in "rank the open projects and start one". Every other unknown, such as a cause, a requirement, a better shape or where old work stopped, belongs to the chart, because routes start with it.

1. **Search** with plain tools; for a question that they can't settle, take the row that `forks` finds. A search that must itself leave a checked result, such as a report, is a task of its own: chart it first.
2. **Pick.** Show what you found and ask which to take: "start one of them" leaves the pick to the user. If they said "you choose", or are away, take the one that the facts favour and say why.

Done when one piece of work is picked: you can name what will change and where. Then start again at [one skill](../SKILL.md#one-question-one-skill) with that piece as the task.

## Chart

1. **Destination.** Write down what will be true at the end and the check that proves it. Done when both stand in one line each, or the route starts with an interview because the user has to say them.
2. **Spine.** Run `skills execute`, a search that always finds something, and act on its warning if it says that OMC has changed. Then take the row in [routes.md](routes.md) that matches the work. Done when one row fits and a fact rules out its neighbours; a task of two kinds is two routes, one after the other.
3. **Triggers.** Go through [triggers.md](triggers.md) from top to bottom and answer every row from the task, the repo and the diff. Each yes adds its leg at that place. Done when every row has a yes, a no, or "not known until <leg>", which is fog.
4. **Forks.** No leg is the only way. Run `forks`, mark each question that holds a leg of this route and that this task really puts, print those tables by the question's words, and settle them by the rules in [forks.md](forks.md). A leg inside a recipe or a driver is settled by it, unless a fact of this task speaks for another row. Done when each other leg has beaten its neighbours by a fact, or made way for one of them.
5. **Fold.** A route of one leg that edits nothing skips this step. Otherwise drop each leg that another leg already contains, with [folds.md](folds.md). Done when no work would be done twice and one skill at most owns the loop.
6. **Order.** A leg follows the legs whose result it reads. Everything that edits comes before the last `verify`, because a later edit voids its evidence. ⌨ legs go to the start or the end where they can. When the user will be away, ask for every ⛔ before the run starts; without an answer, leave out an optional leg and say so, and halt only at one that needs consent or can't be undone. Done when every leg's needs are met by the legs before it.
7. **Show the route**: one line of legs, those that run side by side joined by a plus, with ⌨ where only the user can start one and ⛔ where the user decides. Then one line per leg that a trigger added, with the fact that called for it, and one line per fork that you settled: "`architect`, not `ralplan`: the shape is open but easy to undo; live data would add `ralplan`". Ask with AskUserQuestion only what changes the route.

A route of three legs or more goes into the task list, one task per leg, each blocked by the legs that it needs, with the fog as a last task. Write the destination, the route and each finished leg's result into OMC's notepad as well, because `recall` reads that after a crash and not the task list.

## Walk

Repeat until the destination's check has passed, or the route is halted and the user knows what would free it:

1. **Take the frontier.** Legs that only read start side by side, their agents in one message, and all of them end before anything is edited; the pairs in [folds.md](folds.md#not-side-by-side) run apart. Of the others take one: it edits, measures, stops for the user or owns the loop. For each, read its body for what it needs and when not to use it. A leg whose body rules it out leaves the route; if it was the spine, choose the spine again with what the body said. Before a driver, look at what older work left in `.omc/`: [folds.md](folds.md) says which files it would take for its own.
2. **Run it** as [one question, one skill](../SKILL.md#one-question-one-skill) says. Say which leg and why in one line. Pass on what earlier legs yielded: many leave their result only in the conversation, so put it in the brief, and in a file before a new session or a team.
3. **Chart again** from its result, with the last table of [triggers.md](triggers.md#what-a-result-calls-for): add, drop or reorder legs, fold again if you added any, and turn fog into legs.

Where the walk stops for the user: [the stops](../SKILL.md#where-a-run-stops-for-the-user).

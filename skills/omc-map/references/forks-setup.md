# Forks: setup

## OMC is missing, old or broken

| How                                                           | What it does                                                                    | When                                                                | Why, and the price                                                                                              |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `whats-new` ⌨                                                 | Asks about each switch that waits, and writes the accepted ones to the settings | All works, and new switches wait for a decision                     | An answer per switch, on record. It updates and repairs nothing                                                 |
| `omc update` in a terminal, or the plugin's own update        | Fetches the new version                                                         | OMC is old                                                          | The only row that changes the version. A restart, then `omc-setup`                                              |
| `hud setup`                                                   | Writes the status line and its wrapper again                                    | Only the status line is missing or broken                           | One script. It leaves another tool's status line alone. A restart                                               |
| `omc-setup` ⛔; `--local` or `--global` for `CLAUDE.md` alone | Installs `CLAUDE.md`, then the settings; resumes if interrupted                 | Never set up, or just updated                                       | If configured already, it offers a short refresh. Questions; it finds no faults                                 |
| `omc-doctor` ⛔                                               | Checks version, hooks, `CLAUDE.md`, Node and cache, then offers fixes           | It is set up, and something fails without a clear cause             | Finds duplicate hooks and stale parts. Long; it asks before each risky change and leaves the update to the user |
| `debug`                                                       | Hunts the cause of one wrong behaviour                                          | The doctor's report is clean, and one hook or mode still misbehaves | Reaches past the installation. An investigation                                                                 |

## Find the right skill

| How                                | What it does                                                     | When                                                   | Why, and the price                                                                            |
| ---------------------------------- | ---------------------------------------------------------------- | ------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| No skill: read your own skill list | Matches the request to a description                             | One description plainly fits                           | Free. The skills that only the user can start aren't in it                                    |
| `omc.py skills <word>`             | Searches the installed names and descriptions, manual ones apart | You have a word for the job, not the name              | Always the installed version. Matches words, doesn't judge                                    |
| This map                           | Asks for facts, compares paths, chains the legs                  | The task needs several skills, or several would do     | Reasons and an order. The longest read, and it can lag behind a new OMC                       |
| `map <job>` ⌨                      | Looks the job up in OMC's own table                              | The user wants OMC's own answer for one job            | Ships with OMC, so its version fits. One skill per job, no reasons                            |
| `execute`                          | Does the work without a special procedure                        | Nothing fits, and it is ordinary work for one session  | No detour. No procedure is left behind                                                        |
| `figure-it-out`                    | Designs a playbook, runs it on the real task and saves it        | Nothing fits, and it comes back or the stakes are high | A checked procedure to run again. Dear for one small job; an OMC update can break its anchors |

## The agent got worse, or the agent setup is slow

| How                                   | What it does                                                                 | When                                                                      | Why, and the price                                                                           |
| ------------------------------------- | ---------------------------------------------------------------------------- | ------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| No skill: `/model`, then `/context` ⌨ | Shows the model and what fills its window                                    | It got worse in this session, and you want the two likeliest causes first | Seconds. Then `/compact` or `/clear`; other causes stay hidden                               |
| `agent-quality` ⌨                     | Walks through model, context, memory, skills and compaction, likeliest first | Those two look right, or it forgets facts or lost an ability              | One checkable fact per step. It diagnoses; the user runs most of the commands                |
| `correct`                             | Makes the mistake impossible, or has a check catch it                        | It isn't worse overall: the same mistake came back                        | It stops for every session. A change to code or CI, shown to catch the old mistake           |
| `omc-doctor` ⛔                       | Checks the installation                                                      | Every new session lacks OMC's skills or hooks                             | See the first table                                                                          |
| `agent-topology` ⌨                    | Counts what each handover between agents costs and buys                      | Several agents: slow, always of one opinion, or one more is planned       | It may tell you to drop agents. A verdict, no change; without a transcript only a prediction |

## Which model or account does the work

| How                                                     | What it does                                                                    | When                                              | Why, and the price                                                                                        |
| ------------------------------------------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `/model <name>` ⌨                                       | Switches this session                                                           | You want another Claude model for everything here | At once. Named agents keep their own model                                                                |
| No skill: name a model in the Agent call                | Sets it for that one agent                                                      | One leg is harder or simpler than the rest        | Nothing saved, nothing to undo. Claude only                                                               |
| No setting ⛔                                           | `interrogate` and `arena`, asked for mixed seats, take claude, codex and gemini | Any three vendors will do                         | Nothing to edit. It runs through `omc team`, which needs `tmux`; a missing CLI costs that seat            |
| `ask codex "<question>"` ⛔, or `ask gemini`            | Sends one prompt to another vendor                                              | One answer from outside is enough                 | No setup in OMC. That vendor's CLI, and it sees the prompt                                                |
| `models` ⛔                                             | Sets vendor, model and effort for each `team` role                              | The same roles should always run elsewhere        | A lasting choice, checked for three seats of one family. Only for teams started later; it installs no CLI |
| `accounts status`, `accounts pin <id>`, `accounts auto` | Shows the pool, ties this session to one account, or unties it                  | The model is right, the account isn't             | Works from the next request. Needs a provider profile with its pool on; accounts are added in a terminal  |
| `omc wait --start`                                      | Waits for the limit to reset and resumes the session                            | There is one account, and it has hit its limit    | No second account. Time, and sessions in `tmux`                                                           |

## Hear from a run

Choose by where the user will be. A run overnight takes a message and a record, not one of them.

| How                                    | What it does                                             | When                                               | Why, and the price                                                                                                                     |
| -------------------------------------- | -------------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| No skill: look at the terminal         | Reads what it prints                                     | The run is short, or the user sits there           | Free. An open question waits until somebody looks                                                                                      |
| `hud`; `hud full` for a line per agent | Shows mode, round, context and agents in the status line | The user is at the machine, doing something else   | Always there. A restart after the first setup, and nothing reaches a phone                                                             |
| `omc lookout scan --brief "<task>"`    | Reports dangers in the brief and the worktree            | Before the user leaves                             | Warns while it can still be changed. It says nothing during the run and blocks nothing                                                 |
| `configure-notifications` ⛔           | Has OMC write to Telegram, Discord, Slack or a webhook   | The user will be away, and a question mustn't wait | Reaches them anywhere. A token or URL from the user, and silence unless the session starts as `omc --telegram`, or that service's flag |
| `show-me-your-work`                    | Writes down each decision as it is made                  | Somebody will check the run afterwards             | Reasons that the final report leaves out. It has to start with the run, and it alerts nobody                                           |
| `babysit`                              | Looks at the PR once and fixes what blocks it            | The run has ended in an open PR                    | It acts on red checks and comments. One look per call                                                                                  |
| `ketchup`                              | Tells what happened since the user's last message        | The user is back and nothing was set up            | Needs no preparation, and lists each open decision with a recommendation. They learn of it late                                        |

## The session is for documents, not code

| How                                          | What it does                                                                                   | When                                                | Why, and the price                                                              |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------- | --------------------------------------------------- | ------------------------------------------------------------------------------- |
| No skill: say so in the prompt               | Tells you what the work is                                                                     | One document                                        | Free. Said again in the next session                                            |
| `technical-writing`                          | Brings the standard for the text itself                                                        | The question is how it reads, not which agents help | Better prose. It changes no setting                                             |
| `km on` ⌨, or `km auto` to decide per prompt | Stores the project's kind of work; a hook then names agents for documents and asks for sources | The project is mostly research, writing or analysis | Set once per project. No note without `OMC_KNOWLEDGE_MODE=1`; it limits nothing |

## Tell a loop when to stop

Which loop to take is the fork in [forks-build.md](forks-build.md#keep-going-who-owns-the-loop).

| How                                            | What it does                                                  | When                                     | Why, and the price                                                                               |
| ---------------------------------------------- | ------------------------------------------------------------- | ---------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `/goal <condition>` ⌨, in the user's own words | Runs until the condition holds                                | One command and its exit code say it all | Immediate. A vague condition never ends                                                          |
| `goal-draft <intent>` ⌨                        | Writes outcome, checks, limits and budget, and validates them | The end is checkable, but not yet worded | Real commands from the repo, one round of questions. It starts nothing: the user pastes the line |
| `deep-interview` ⛔                            | Asks until the outcome is decided                             | Nobody can say what done means           | The end gets decided, not only worded. The user's time                                           |

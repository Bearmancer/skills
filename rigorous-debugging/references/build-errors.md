# Build, compile and type errors

A fast lane: the build command is the feedback loop, the error list is the evidence, and the goal is a green build with the smallest diff. No refactoring, no redesign, no feature work. If the errors stem from a design problem, do not reshape code to hide it: carry the finding into the fix offer as an architectural option beside the build fix.

## 1. Detect the build system and collect every error

| Indicator                            | Command                                                                              |
| ------------------------------------ | ------------------------------------------------------------------------------------ |
| `package.json` with a `build` script | the project's `build` script via its package manager                                 |
| `tsconfig.json`                      | `bunx tsc --noEmit --pretty --incremental false` (all errors, no cache)              |
| `Cargo.toml`                         | `cargo build 2>&1` or `cargo check`                                                  |
| `go.mod`                             | `go build ./...` and `go vet ./...`                                                  |
| `pyproject.toml`                     | the project's configured type checker through `uv run` (mypy, pyright, basedpyright) |
| `pom.xml` / `build.gradle(.kts)`     | `mvn compile` / `.\gradlew compileKotlin` or `compileJava`                           |

Prefer the repository's own command (its CI config shows the real one) over a guess. Language-server diagnostics, where the host exposes them, give the full list fastest for TypeScript.

Run it, capture stderr in full, and count the errors.

## 2. Group and order

1. Group errors by file.
2. Order by dependency: imports, missing modules and type definitions first, then logic and type mismatches. One missing export can cause twenty downstream errors.
3. Prioritise build-blocking errors, then type errors, then warnings.

## 3. Fix one error at a time

Work on [step 8](../SKILL.md#8-prepare-and-prove-the-fix-without-committing-to-it)'s copy; the green build is the fix proof, and the offer and apply follow steps 9 and 10. For each error:

1. Read the whole message (expected versus actual) and about ten lines of context around the cited line.
2. Identify the cause: missing import, wrong type, absent dependency, config mistake.
3. Make the minimal edit.
4. Re-run the build; confirm that error is gone and nothing new appeared.
5. Report progress as `X/Y errors fixed`.

| Error                               | Usual minimal fix                                                                                |
| ----------------------------------- | ------------------------------------------------------------------------------------------------ |
| `implicitly has an 'any' type`      | Add the type annotation                                                                          |
| `Object is possibly 'undefined'`    | Ask why it can be undefined first; narrow with a check only if `undefined` is a legitimate state |
| `Property does not exist on type`   | Add it to the interface, or fix the wrong property name                                          |
| `Cannot find module`                | Check the path and tsconfig `paths`, then whether the package is installed                       |
| `Type 'X' is not assignable to 'Y'` | Read both definitions; fix the narrower one or convert at the boundary                           |
| Generic constraint violated         | Add `extends { ... }` to the type parameter                                                      |
| Hook called conditionally           | Move hooks to the top level of the component                                                     |
| `await` outside async               | Mark the function `async`, then fix its callers                                                  |
| Circular dependency                 | Find the cycle in the import graph; extract the shared piece                                     |
| Version conflict                    | Read the manifest's constraints and the lockfile; align to the latest compatible version         |
| Build tool misconfiguration         | Read the config file and compare with the tool's documented defaults                             |

A "possibly undefined" or null error is often a real bug announcing itself: silencing it with `!` or a blanket `?.` is symptom fixing. Trace where the value comes from (see [localise.md](localise.md)).

## 4. Put it in the fix offer when

Keep investigating to the cause; these are not reasons to stop and wait. They change what the offer in [SKILL.md step 9](../SKILL.md#9-offer-the-final-fix) contains:

- a fix introduces more errors than it resolves: [reframe](research-loop.md#reframe), and offer the narrower fix only once the cause is understood;
- the same error survives three attempts: a deeper cause; reframe, then offer the architectural alternative if that is where it points;
- the fix needs an architectural change rather than a build fix: offer it as a labelled option beside the smaller one;
- the errors come from missing dependencies that need installing, or from a major-version upgrade: installing or upgrading changes the environment, so it is an option in the offer, never a probe.

## 5. Success

- The build command exits 0, and the type checker exits 0.
- No new errors were introduced, and the tests still pass.
- Lines changed meet the [green bar](fix-and-verify.md#green).

This is the bar for step 10's report: each error fixed is a `Fix:` line, and an error left unresolved makes it a not-fixed report.

## Cache resets, as a probe

Stale caches do cause phantom errors, but clearing them is a probe, not a fix: record it first, then move the framework's build cache aside (`Rename-Item .next .next.bak-<hex>`; the same for `node_modules/.cache`, `target/`, `__pycache__/`), never delete it, and rebuild. If the error vanishes, the finding is "stale cache"; say which one, and remove your `.bak-<hex>` copy at cleanup. Reinstalling dependencies from the lockfile changes the environment, so it is an option in the fix offer, not a probe. Never delete a lockfile to make a build pass.

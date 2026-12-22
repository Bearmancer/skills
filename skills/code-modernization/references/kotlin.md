# Kotlin playbook

## Target

Find the project's Kotlin version first, in `libs.versions.toml`, the `plugins` block or `pom.xml`. Every form below counts from the version beside it. With no version to find, assume the newest stable one on <https://kotlinlang.org/docs/releases.html> and say so.

For a version newer than any on this page, read its `whatsnew` and `compatibility-guide` pages on kotlinlang.org before you write. Where this page and the compiler disagree, the compiler is right.

## Leave out

- KDoc, license banners, `TODO` stubs.
- Types the compiler infers (`val x: Int = 1`, `fun f(): Unit =`), explicit generics it can infer, `as` after `is`, and `!!` where `?.`, `?:`, `requireNotNull` or a non-null type does it.
- `?: emptyList()` on something that is never null, `.also { }` only to log, `let` on a non-null receiver, an `else ->` for a case the flow has already ruled out.
- An interface with one implementation, a builder for three fields, an `object` of functions that could be top-level.
- `lateinit` for what a constructor parameter can carry, and `data class` for a private value nobody compares, copies or prints. One property makes a `@JvmInline value class`.
- Anything that silences a diagnostic: `@Suppress`, a wildcard import that hides a deprecated name, `-Xannotation-default-target`, a lower `-language-version`. Fix the code.

Use a scope function only where it removes lines. Prefer default and named arguments, trailing lambdas and operators to builder classes, and the JDK as well as the standard library to a dependency.

## Current forms

| Form                                                                                                      | From   | Instead of                                                     |
| --------------------------------------------------------------------------------------------------------- | ------ | -------------------------------------------------------------- |
| `typealias` nested in the class that uses it                                                               | 2.3.0  | a file-level alias for one class                               |
| `kotlin.time.Clock`, `kotlin.time.Instant`                                                                | 2.3.0  | `System.currentTimeMillis()`, a library clock in common code   |
| [Explicit backing field](#explicit-backing-field)                                                         | 2.4.0  | `private val _x` behind `val x`                                |
| [Context parameter](#context-parameters)                                                                  | 2.4.0  | a context receiver, a parameter passed down through every call |
| `@all:Ann`                                                                                                | 2.4.0  | the same annotation repeated for `@param:`, `@field:`, `@get:` |
| `kotlin.uuid.Uuid`: `random()`, `parseOrNull(s)`                                                          | 2.4.0  | `java.util.UUID` away from a Java API                          |
| `Uuid.generateV7()`, ordered by time                                                                      | 2.5.0  | a hand-made sortable id                                        |
| `u.toBigInteger()` on `UInt` and `ULong`                                                                  | 2.4.0  | `BigInteger(u.toString())`                                     |
| [Name-based destructuring](#destructuring)                                                                | 2.5.0  | positions that happen to line up                               |
| `const val` from `trim()`, `uppercase()`, an enum's `.name`, unsigned arithmetic                          | 2.5.0  | a `val` computed at start-up                                   |
| [`val _ = f()`, `@MustUseReturnValues`](#results-nobody-reads)                                            | 2.5.0  | a result dropped in silence                                    |
| `@IntroducedAt("1.2")` on each optional parameter added to a published API                                | 2.5.0  | `@JvmOverloads`, which stays right in an application           |

Below its version, a form needs an opt-in or does not exist: keep the older form there.

### Explicit backing field

```kotlin
val city: StateFlow<String>
    field = MutableStateFlow("")

fun update(name: String) { city.value = name }
```

Inside the class, `city` has the type of the field; callers see the declared type. It needs a final `val` with no getter or delegate. Keep the `_x` pair for an `open` property, for an `override` in an open class unless it can be `final`, and for a getter that transforms the value.

### Context parameters

```kotlin
context(logger: Logger)
fun save(id: Int) { logger.info("Saving $id") }

context(logger) { save(1) }
```

Give two functions that differ only in their context different names: a call where both contexts are in scope is ambiguous.

### Destructuring

`val (a, b) = user` goes by position (by name only in a build with `-Xname-based-destructuring=complete`), so names that do not match the properties swap values in silence.

```kotlin
(val email, val name = username) = user
val [first, second] = pair
```

Parentheses with `val` inside match by property name, and `name = username` renames. Square brackets state that position is meant. On an older target, give the variables the names of the properties, in their order. `-Xname-based-destructuring=name-mismatch` warns where they differ.

### Results nobody reads

From 2.5.0 the compiler warns where the result of most standard library functions is dropped; on 2.3 and 2.4, `-Xreturn-value-checker=check` turns that on. The mode `full` covers the project's own functions too. Use the result, replace a `map` that is run for its effect with `forEach`, or write `val _ = f()` when dropping it is meant. In a library, mark a class or file whose results matter with `@MustUseReturnValues`, and the exceptions with `@IgnorableReturnValue`. A function that returns what its lambda returns says so with `contract { returnsResultOf(block) }`, under `@OptIn(ExperimentalContracts::class)`.

## Experimental forms

Write one of these only when the build already enables it, or the user asks. In a review, list it under `Needs opt-in (not applied)`. The compiler refuses the form until then, and names the flag or annotation it wants, except where the table does.

| Form                                                                                         | From   | Instead of                                                                                         |
| -------------------------------------------------------------------------------------------- | ------ | -------------------------------------------------------------------------------------------------- |
| `entry.copy()`                                                                               | 2.3.20 | a live `Map.Entry` kept while the map changes                                                      |
| `val xs: MutableList<String> = ["a", "b"]`                                                   | 2.4.0  | `mutableListOf("a", "b")`                                                                          |
| `getOrPutIfMissing`, `getOrPutIfNull`, `getOrElseIfMissing`, `getOrElseIfNull`               | 2.4.0  | `getOrPut` on nullable values, where a stored null counts as missing                               |
| `send(emailSender = s)`, a context argument by name (`-Xexplicit-context-arguments`)        | 2.4.0  | two names for functions that differ only in context                                                |
| `xs.allDistinct()`, `allDistinctBy { }`, `allEqual()`, `allEqualBy { }`                      | 2.4.20 | `xs.distinct().size == xs.size`                                                                    |
| `assertEquals(a, b) { "msg $x" }`, and the same on the other `kotlin.test` assertions        | 2.4.20 | a message built when the test passes too                                                           |
| `StackTraceRecoverable<T>` from `kotlin.coroutines.debug`                                    | 2.4.20 | an exception with extra constructor arguments that coroutines cannot copy, so it loses its origin  |
| `ifOrNull(cond) { }`, `flag.onTrue { }`, `flag.onFalse { }`                                  | 2.5.0  | `if (cond) value else null`                                                                        |
| `companion { }` blocks, `companion val Type.x`                                               | 2.5.0  | `companion object { @JvmStatic .. }`, an empty companion kept for extensions                       |
| `value class` with several properties, `sealed value class`, `value object` (`-Xfull-value-classes`) | 2.5.0  | a data class whose identity means nothing                                                          |
| `kotlin.text.unicode.CodePoint`                                                              | 2.5.0  | a `Char` loop over text with emoji, which splits them                                              |

## Check

1. **Build.** Run the project's own `gradlew` or `mvn` compile task, or `kotlinc` for loose files. Fix every error, then build again: warnings appear only once no error is left. Fix those too. A deprecation message names its replacement.
2. **Scan** for what the build says nothing about, and for what breaks on a later version:

   ```
   uv run <skill dir>/scripts/scan_kotlin_antipatterns.py <path> --target <version>
   ```

   `<skill dir>` is the folder that holds `SKILL.md`. Each finding prints its replacement, and `--help` explains the levels. Fix every finding, except a namesake the scan took for the real API and a case this page rules out. In a review, add `--include-experimental` for the list of what needs an opt-in. Without a build, the scan is the whole check: say so.

Run a script with `kotlinr`; before 2.4.20 that command is `kotlin`.

## Review

Open with the target, and list what needs an opt-in between the rows and the code:

```
Target: Kotlin 2.4.21 (libs.versions.toml)

Foo.kt:12  `context(Logger)`          ->  `context(logger: Logger)`
Foo.kt:30  `private val _x` + getter  ->  explicit backing field

Needs opt-in (not applied): collection literals, `-Xcollection-literals`
```

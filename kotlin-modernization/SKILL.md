---
name: kotlin-modernization
description: Use when writing, reviewing, refactoring, migrating or explaining Kotlin code or build config (.kt, .kts, build.gradle.kts, libs.versions.toml, Compose, KMP), when a build fails on a removed API or opt-in, or for deprecation and upgrade questions. Shortest possible code.
---

# Kotlin, shortest

Fewest lines, fewest tokens. Model knowledge of Kotlin skews old, so a superseded form is never written when a modern one exists. If the replacement needs a compiler flag the project lacks, say so in one line and still write the modern form.

Do not narrate substitutions. Modern code is the default, not a talking point.

## Never write

- Comments, KDoc, license banners, `TODO` stubs.
- Types the compiler infers: `val x: Int = 1`, `fun f(): Unit =`, redundant explicit generics, `as` casts after `is`, `!!` where `?.`, `?:`, `requireNotNull` or a non-null type is available.
- `@Suppress`, `@file:Suppress("DEPRECATION")`, wildcard imports that dodge a deprecated name, `-Xannotation-default-target`, a dead `else ->` the flow already exhausts.
- Single-use helpers, one-implementation interfaces, wrapper classes, config objects, `main()` + `if` guard in a script, a builder for three fields.
- `lateinit` for something a constructor parameter can carry; `data class` for a value nobody destructures or prints; `object` holding functions that could be top-level.
- Defensive `?: emptyList()`, `.also {}` for logging-only, `let` where the receiver is already non-null.
- Third-party library when stdlib or the JDK does it.

## Commands

- Audit: `uv run scripts/scan_antipatterns.py <path...>` (`--target <version>`, `--json`, `--strict`, `--include-experimental`, `--list-rules`). Fix every `error` and `warn`.
- Run: the project's own `gradlew`/`gradle` task, or the `kotlinr` runner. Never the old `kotlin` command.
- Detail with code samples: `references/language.md`, `references/stdlib.md`, `references/build-tooling.md`, `references/web-wasm-native.md`, `references/version-gates.md`.

## Syntax

Old to new. `(flag)` marks a form that needs a compiler flag or `@OptIn` the project may not have: write it only when the build already enables it or the user asks.

### Declarations

- `val x: StateFlow<T> get() = _x` plus `private val _x = MutableStateFlow(..)`, and `_x.asStateFlow()` / `.asSharedFlow()` to one property with an explicit backing field: `val x: StateFlow<T>` then `field = MutableStateFlow(..)`; works for any `ArrayList` exposed as `List`
- `context(Logger)` to named context parameters `context(logger: Logger)`, accessed by name; overloads differing only by context need distinct names or explicit arguments `f(emailSender = s)`; repeated contexts via `context(a, b) { }`
- `fun f() = ... ?: return -1` to a declared return type, or drop the `return`
- `[a, b]` outside annotations to `arrayOf(a, b)`; collection literals `[..]` (flag)
- `obj::javaClass` to `obj.javaClass`, or `Foo::class.java`
- File-level `typealias` used by one class to a nested alias inside that class
- `@param:`/`@field:` pairs by habit to `@all:Ann`, or one explicit target
- `if (cond) value else null` to a plain `if` (or `ifOrNull { }`, `.onTrue {}` / `.onFalse {}` (flag))
- Long `if/else` chains on a value to exhaustive `when`, subject in a `when (val x = ..)`

### Classes and values

- `value class Id(val v: Long)` to `@JvmInline value class Id(val v: Long)`; `inline` where intended; multi-property and `sealed value class` and `value object` are (flag)
- `data class` with one property to a value class; without destructuring or equality needs to a plain class
- Position-based destructuring when names differ from properties (silent swap) to name-based `(val email, val username) = user`, rename form `(val mail = email, val name = username)`; `(val x, val y)` (flag until it is the default), else keep names equal to properties
- `@JvmOverloads` to grow a published API to `@IntroducedAt("1.2")` per new optional parameter (flag); in an application, `@JvmOverloads` for Java callers is fine
- Hand-written `companion object { @JvmStatic }` and `Foo.Companion` shims to `companion { }` blocks and `companion val Type.X` extensions (flag)
- Discarded results: `name.trim()` alone, `items.map { sideEffect(it) }` to `val trimmed = ..`, `items.forEach { }`, `val _ = call()` to discard on purpose; `@MustUseReturnValues` on a scope, `@IgnorableReturnValue` on droppable helpers, `contract { returnsResultOf(block) }` for higher-order helpers
- `is` between incompatible types, inline functions exposing less-visible types, `::class` on a nullable reified parameter, `init` in an anonymous object assigning a later property, `getValue`/`setValue` with the wrong arity, `inline` on enum entries, a companion needing opt-in without `@OptIn`: none compile; fix the code, do not lower the language version

### Strings and collections

- `toUpperCase()/toLowerCase()` to `uppercase()/lowercase()`; `capitalize()/decapitalize()` to `replaceFirstChar { it.titlecase() }` / `{ it.lowercase() }`
- `"$" + x` and `String.format` to string templates `"$x"`, `"${a.length}"`; `joinToString(", ", "(", ")")` instead of manual prefix/suffix/separator loops
- `appendln` to `appendLine`; passing `Any?` to `append` to a typed overload or a template
- `sumBy/sumByDouble` to `sumOf`; `filter/map` chains that rebuild a list to `asSequence()` when the list is large or the chain is long, and drop back with `.toList()`
- `readLine()!!`, `readLine()` to `readln()` / `readlnOrNull()`
- `c.toInt()`, `n.toChar()` to `c.code`, `Char(code)`, `c.digitToInt()`, `c.digitToIntOrNull()`
- `s.subSequence(start = a, end = b)` to `subSequence(startIndex = a, endIndex = b)`
- `xs == xs.sorted()`, `zipWithNext().all { (a, b) -> a <= b }` to `isSorted()`, `isSortedBy`, `isSortedDescending`, `isSortedWith`, `isSortedByDescending`
- `xs.distinct().size == xs.size`, `.size <= 1` to `allDistinct()`, `allDistinctBy {}`, `allEqual()`, `allEqualBy {}` (flag)
- `getOrPut` on a `Map<K, V?>` to `getOrPutIfMissing` / `getOrPutIfNull` / `getOrElse...` (flag), saying which meaning you want
- `mapOf(..).entries` views held across mutation to snapshot first with `it.copy()`, then `removeAll(snapshot)` (flag)
- `BigInteger(u.toString())` to `u.toBigInteger()` for `UInt`/`ULong`
- A Java `@Unmodifiable` collection assigned to `MutableList` to a read-only type, or `toMutableList()` when mutation is wanted
- `Iterable.intersect()/subtract()` relying on identity to explicit `equals`-based logic

### Numbers, time, identity

- `System.currentTimeMillis()` for domain time, and library clocks in common code, to `kotlin.time.Clock` / `kotlin.time.Instant`
- `java.util.UUID.randomUUID()` in common code to `kotlin.uuid.Uuid.random()`; `try { Uuid.parse(s) } catch` to `Uuid.parseOrNull(s)` (also `parseHexDashOrNull`, `parseHexOrNull`); time-ordered ids via `Uuid.generateV7()` (flag); keep `java.util.UUID` only at a Java boundary
- `kotlin.io.createTempFile/createTempDirectory` to `kotlin.io.path.createTempFile/createTempDirectory`
- `InputStream.readBytes(estimatedSize)` to `readBytes()`
- Looping a `String` by `Char` to claim emoji handling to `CodePoint` iteration and counting (flag)

### Coroutines

- `AbstractCoroutineContextKey`, `getPolymorphicElement()`, `minusPolymorphicKey()` to a plain `CoroutineContext.Key`
- `Random.nextDouble(until)` with a non-finite bound (now a contract error)
- An exception with extra constructor args losing stack-trace recovery to implementing `StackTraceRecoverable<T>` with `copyForStackTraceRecovery()` (flag)

### Tests

- Eager assertion messages `assertEquals(a, b, "msg $expensive")` to the lazy form `assertEquals(a, b) { "msg $expensive" }` (flag); applies across `assert*`
- Test code shared through `api(..)` dependencies to `testImplementation(..)` and Gradle test fixtures

### Build and tooling

- `kotlinOptions { jvmTarget = ".." }` to `compilerOptions { jvmTarget.set(JvmTarget.JVM_21) }`
- `testApi(..)` to `testImplementation(..)`
- `org.jetbrains.kotlin.android` with AGP 9+, `androidTarget {}` in KMP to the AGP built-in Kotlin, `com.android.kotlin.multiplatform.library`, `android {}`
- `kotlin { sourceSets }` on the Android extension to `android { sourceSets { .. } }`
- `kotlin.native.cacheKind` to `disableNativeCache(version = .., reason = .., issue = ..)` in `binaries.framework {}`, and only as a written, temporary exception
- `CInteropProcess` `destinationDir` to `destinationDirectory.set(..)`, `konanVersion` to `kotlinNativeVersion`, `getPluginArtifactForNative()` to `getPluginArtifact()`
- ABI tasks `checkLegacyAbi`/`updateLegacyAbi` and `abiValidation { legacyDump {} }`, `klib { enabled }` to `checkKotlinAbi`/`updateKotlinAbi` with settings directly in `abiValidation {}`
- Compose plugin `enableStrongSkippingMode`, `enableIntrinsicRemember`, `enableNonSkippingGroupOptimization`, `stabilityConfigurationFile` to `featureFlags` and `stabilityConfigurationFiles`
- `kotlin-dsl` plus an explicit `kotlin("jvm")` in one project to letting `kotlin-dsl` supply it, pinning `embeddedKotlinVersion`, or dropping `kotlin-dsl`
- Maven: hand-listed source roots, an explicit `kotlin-stdlib` dependency, `kotlin-maven-allopen` for JPA to `<extensions>true</extensions>` on `kotlin-maven-plugin` (`kotlin-maven-noarg` already brings all-open)
- `js(IR)`, `js(LEGACY)`, `kotlinArtifacts {}`, a custom `targetHierarchy`, an out-of-process compiler strategy to `js { }`, the current binaries DSL, the default hierarchy template, daemon or in-process
- A manual `qualifiedName` workaround on Wasm to plain `KClass.qualifiedName`; `wasmExports` JS API to `kotlin.wasm.unsafe.wasmMemory`; new designs on `@nativeInvoke` (it is a temporary bridge)
- `withJava()` in KMP to the compiler's deprecation hint
- Running the compiler on a JDK below 17 to JDK 17+; `-Xallow-pre-17-runtime-jdk` is a temporary opt-out
- `-language-version` below 2.0, and K1, to language version 2.x; lowering the language version to "fix" a build is never the fix
- An `@Unmodifiable`-style warning left in place, and `@BuilderInference`, to removed

## Structure cuts

- Inline a function called once. Delete a parameter every caller passes the same value for. Delete an `else` after `return`/`throw`.
- Return the expression: no `val` assigned and immediately returned.
- Scope functions: `apply`/`also`/`let`/`run`/`with` only where they remove lines; a chain of `.also {}` calls is statements, not brevity.
- Loop over data instead of copy-pasted blocks; table-drive repeated branches with a `when` or a map.
- Trailing lambda, operator overloads, destructured parameters, default arguments and named arguments instead of builder classes.
- Stdlib and JDK before a dependency; no abstraction nobody calls.

## Review mode

Target line, then one row per change, then the corrected code. No prose.

```
Target: Kotlin 2.4.21 (assumed: no version found in libs.versions.toml)

Foo.kt:12  `context(Logger)`                ->  `context(logger: Logger)`
Foo.kt:30  `private val _x` + getter        ->  explicit backing field `field = MutableStateFlow(..)`
Bar.kt:5   `xs == xs.sorted()`              ->  `xs.isSorted()`
build.kts  `kotlinOptions { jvmTarget = }`  ->  `compilerOptions { jvmTarget.set(JvmTarget.JVM_21) }`

Needs opt-in (not applied): collection literals -> add `-Xcollection-literals`.
```

Order: will not compile on target, then deprecated, then superseded. Keep the reason in the arrow cell.

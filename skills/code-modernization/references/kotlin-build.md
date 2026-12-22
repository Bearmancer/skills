# Kotlin builds and the targets other than the JVM

Read [kotlin.md](kotlin.md) first. This page holds what a build does not tell you by itself.

## Upgrade a build

1. Read what the build says: `./gradlew help --warning-mode all`, then the compile task. Each deprecated or removed option names its replacement, except one that is reported as an `Unresolved reference`: for those, run the scan in [kotlin.md](kotlin.md#check), which knows the common ones, or look in the guides of step 2.
2. Read the compatibility guide of each language release between the old version and the new one, `https://kotlinlang.org/docs/compatibility-guide-<XY>.html`. Behaviour changes appear only there. The Gradle and AGP versions that each release supports are in the table at <https://kotlinlang.org/docs/gradle-configure-project.html>.
3. Delete a pinned `languageVersion` or `apiVersion`, and fix what comes up. A library that pins one for its consumers keeps it, at a version the compiler still takes.

Done when `help` and the compile task run with no Kotlin warning.

## Gradle

- **JDK:** from 2.5.0 the compiler itself runs on JDK 17 or later. That is the JDK of Gradle or Maven (`JAVA_HOME`, `org.gradle.java.home`); `jvmToolchain` does not change it. The bytecode version is separate. `-Xallow-pre-17-runtime-jdk` only delays this.
- **JVM target:** let the toolchain set it. Write `jvmTarget` only where the bytecode must be older than the JDK.
- **`kotlin-dsl` and `kotlin("jvm")` in one project** are not supported together. Leave out `kotlin("jvm")`, pin it to `embeddedKotlinVersion`, or drop `kotlin-dsl`.
- **Android:** AGP 9 and later compile Kotlin themselves, so delete `org.jetbrains.kotlin.android`. A multiplatform library moves to `com.android.kotlin.multiplatform.library`, and `androidTarget { }` becomes `android { }`. Source sets go in `android { sourceSets { } }`.
- **Kotlin plugin:** one version, in the root project, with `apply false`; modules name the plugin without a version. Loaded twice, it is an error from 2.5.0.
- **Speed:** put `org.gradle.configuration-cache=true`, `org.gradle.caching=true` and `org.gradle.parallel=true` in `gradle.properties`, all off by default. They pay from a few modules up. Use KSP, not kapt, for each processor that supports it.
- **Incremental builds:** `kotlin.incremental.native=true` for Native debug builds is in beta from 2.4.20, and `kotlin.jvm.enableIncrementalCompilationOfCommonSources=true` for `commonMain` is experimental from 2.5.0.
- **ABI validation:** from 2.3.20 `check` runs `checkKotlinAbi`, so commit the output of `updateKotlinAbi` with an API change.
- **Module name:** from 2.4.0 the default is `{group}:{project_name}` on every platform. `compilerOptions.moduleName` sets the old one where something depends on it.
- **Generated sources:** `generatedKotlin.srcDir(..)` on the source set, and `allKotlinSources` to read them all. Both are experimental, from 2.3.0.

## Maven

- `<extensions>true</extensions>` on `kotlin-maven-plugin` finds the source roots and adds `kotlin-stdlib` from 2.3.20, and takes the JVM target from Java's settings from 2.4.0. Delete the hand-written copies of these.
- From 2.3.20, `kotlin-maven-noarg` with the JPA preset brings all-open too, as does the Gradle `kotlin.plugin.jpa` plugin. Delete the separate all-open setup and constructors written only for JPA.
- For kapt from 2.4.0, list each processor in `annotationProcessorPaths` and set `includeCompileClasspath` to `false`.

## Kotlin/JS

| Need                                         | Form                                                                                                                    | From                                                           |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| Default export                               | `@JsExport.Default`                                                                                                     | 2.3.0                                                          |
| `external` declarations from one namespace   | `@JsQualifier("pkg")` on each, in any file                                                                              | 2.3.0                                                          |
| The companion of an exported interface       | `Foo.Companion.bar()` from JS, or `@JsStatic` on the member for `Foo.bar()`, with `@OptIn(ExperimentalJsStatic::class)` | 2.3.0                                                          |
| A `suspend fun` that JS can await            | `@JsExport` on it                                                                                                       | 2.4.0; 2.3 needs `-Xenable-suspend-function-exporting`         |
| A suspend lambda that JS can await           | export it                                                                                                               | 2.4.20 with `-Xsuspend-lambda-exporting`                       |
| `Long` as `BigInt`, modern output            | `compilerOptions { target.set("es2020") }`                                                                              | 2.5.0; from 2.2.20 with `-Xes-long-as-bigint`                  |
| A Kotlin interface implemented in TypeScript | `readonly [Foo.Symbol] = true`; default bodies through `Foo.DefaultImpls`                                               | 2.3.20 with `-Xenable-implementing-interfaces-from-typescript` |
| An exported interface with no `is` check     | `@JsNoRuntime` on it, and TypeScript needs no `Symbol` marker                                                           | 2.4.0                                                          |
| Tests in a browser                           | `browser { test { chromium() } }`, which replaces Karma                                                                 | experimental; 2.4.20 for JS, 2.5.0 for Wasm                    |

- A class that implements `suspend () -> Unit` fails at run time once it is passed as that type, and the compiler warns only from 2.5.0: use a suspend lambda.
- From 2.4.20, webpack reads any file with `import.meta` as an ES module, which can break one that mixes in CommonJS: call `useEsModules()` on the target.

## Kotlin/Wasm

- From 2.5.0 `wasmJs { }` is stable: delete its `@OptIn(ExperimentalWasmDsl::class)`.
- From 2.3.20 the module initializes itself: delete a call to `_initialize()` from JavaScript, and avoid `@EagerInitialization`, which can run too early.
- `@nativeInvoke` is experimental and temporary: keep it out of a new design.
- For `wasmJs`, the new exception handling needs `-Xwasm-use-new-exception-proposal`. `wasmWasi` has it by default.

## Multiplatform

In common code, use `kotlin.uuid.Uuid`, `kotlin.time.Clock` and `Instant`, not the platform's types. When metadata compilation fails after an upgrade to 2.3.20 or later, compare the versions that the common and platform source sets resolve: the matching became stricter.

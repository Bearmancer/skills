"""Scan Kotlin sources and build files for superseded forms, and print the replacement for each.

  uv run scan_kotlin_antipatterns.py PATH [PATH...] [--target VERSION] [--min-severity LEVEL] [--include-experimental]
                                     [--strict] [--json]
  uv run scan_kotlin_antipatterns.py --list-rules [--target VERSION]

--target is the project's Kotlin version; without it, the newest release the rules were checked against. Severity on it:

  error      does not compile, or fails the build
  warn       compiles with a deprecation warning
  upcoming   silent on the target, a warning or an error in a later version
  modernize  valid, superseded by a stable form that the target already has
  info       needs judgement; shown with --min-severity info

A form whose replacement is still experimental is reported only with --include-experimental.

Exit code: 0 clean, 1 an error was found (with --strict also a warn or upcoming), 2 nothing could be scanned.

The scan reads text, not types: it skips comments and string contents, and can still mistake a namesake for the real API.

To add a rule, take its stages (from which version, which severity) from what `kotlinc` or Gradle of that version prints,
because the compatibility guides differ from it in places. `strings` lets it match inside string literals, `unless` names
the compiler flag that makes the form valid, `keep` is a last test, and a group named `at` marks the line to report. Give
it a case in selfcheck.py.
"""

from pathlib import Path
import argparse, json, re, sys

LEVELS = ["info", "modernize", "upcoming", "warn", "error"]
KT, BUILD, PROPS, TOML, XML, JS = {".kt", ".kts"}, {".kts", ".gradle"}, {".properties"}, {".toml"}, {".xml"}, {".js", ".mjs", ".ts"}
NEWEST = "2.5.0"
ALWAYS_SKIP = {".git", ".gradle", ".idea", ".kotlin", "node_modules"}
OUTPUT_DIRS = {"build", "out", "target"}
RULES = []
# A Kotlin string with no template in it.
LITERAL = r'"""(?:[^"$]|"(?!"")|\$(?![\w{]))*"""|"(?!"")(?:[^"\\$\n]|\\.|\$(?![\w{]))*"'


def version(text):
	m = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?(?:-[\w.]+)?", text)
	if not m:
		raise argparse.ArgumentTypeError(f"not a Kotlin version: {text!r}")
	return tuple(int(n or 0) for n in m.groups())


def rule(id, stages, exts, pattern, message, fix, experimental=False, strings=False, unless=None, keep=None):
	RULES.append({"id": id, "stages": [(version(v), v, level) for v, level in stages.items()], "exts": exts, "rx": re.compile(pattern, re.MULTILINE), "message": message, "fix": fix, "experimental": experimental, "strings": strings, "unless": unless, "keep": keep})


def has_backing_property(m, text):
	return re.search(rf"\bprivate\s+val\s+_{m['name']}\b(?![^\n=]*\bby\b)[^\n=]*=", text)


def can_be_final(m, text):
	if "override" not in m[0] or "final" in m[0]:
		return True
	depth = 0
	for i in range(m.start() - 1, -1, -1):
		depth += (text[i] == "}") - (text[i] == "{")
		if depth < 0:
			header = re.findall(r"^.*\bclass\b", text[max(0, i - 2000) : i], re.MULTILINE)
			return not header or not re.search(r"\b(?:open|abstract|sealed)\b", header[-1])
	return True


def not_own(m, text):
	return not re.search(rf"\bfun\s+(?:<[^\n]*>\s*)?(?:[\w.]+(?:<[^()\n]*>)?\??\.)?(?:{'|'.join(re.findall(r'\w+', m[0]))})\(", text)


def outside_annotation(m, text):
	depth = 0
	for i in range(m.start() - 1, max(-1, m.start() - 5000), -1):
		if text[i] in ")}":
			depth += 1
		elif text[i] in "({":
			if depth:
				depth -= 1
			elif text[i] == "{":
				return True
			elif re.search(r"(?:@[\w.:]+|\bannotation\s+class\s+\w+)\s*(?:<[^<>()]*>)?\s*$", text[max(0, i - 300) : i]):
				return False
	return True


rule("context-receivers", {"2.3.20": "error"}, KT, r"\bcontext\(\s*[A-Z][\w.<>?]*(?:\s*,\s*[A-Z][\w.<>?]*)*\s*\)\s*(?:@[\w.:]+(?:\((?:[^()]|\([^()]*\))*\))?\s+)*(?:(?:public|private|internal|protected|inline|suspend|operator|override|open|abstract|final|data|sealed|const|tailrec|infix)\s+)*(?:fun|val|var|class|interface|object)\b", "Context receivers `context(Type)` are gone.", "Named context parameter: `context(logger: Logger)`, used as `logger.info(..)`.")
rule("backing-property", {"2.4.0": "modernize"}, KT, r"^[ \t]*(?:(?:public|internal|protected|override|final)[ \t]+)*val[ \t]+(?P<name>\w+)\b[^\n={]*?(?:\s*\bget\(\)\s*)?(?:=\s*_(?P=name)\b(?:\.as(?:State|Shared)Flow\(\))?|\{\s*return\s+_(?P=name)\s*\})[ \t]*;?[ \t]*$", "Private `_x` behind a public read-only `x`.", "Explicit backing field, for a property that nothing overrides:\n    val x: StateFlow<T>\n        field = MutableStateFlow(..)", keep=lambda m, text: has_backing_property(m, text) and can_be_final(m, text))
rule("return-in-expression-body", {"2.3.0": "error"}, KT, r"\bfun\b[^\n(={]*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)\s*=\s*(?:(?!\bfun\b|\breturn\b)[^\n;]|\n\s*(?=\?[:.]|\.)|\breturn@)*(?P<at>\breturn\b)(?!@)", "`return` in an expression body without a declared return type.", "Drop the `return` (`?: -1`), or declare the return type.")
rule("javaclass-reference", {"2.5.0": "warn"}, KT, r"::javaClass\b", "`::javaClass` is a property reference, not the class.", "`x.javaClass` for the runtime class, `X::class.java` for a literal.")
rule("suppress-deprecation-file", {"2.4.0": "info"}, KT, r"@file:Suppress\([^)]*\"DEPRECATION\"", "File-wide DEPRECATION suppression; an import of a deprecated name no longer warns.", "Remove it and replace the deprecated calls.", strings=True)
rule("value-class-no-jvminline", {"1.5.0": "error"}, KT, r"^[ \t]*(?:@[\w.:]+(?:\((?:[^()]|\([^()]*\))*\))?\s+)*(?:(?:public|internal|private|actual)\s+)*(?P<at>value\s+class)\s+\w+\s*(?:<[^()]*>)?\s*(?:(?:(?:private|internal|public)\s+)?constructor\s*)?\(\s*(?:@[\w.:]+(?:\((?:[^()]|\([^()]*\))*\))?\s+)*(?:(?:private|internal|public)\s+)?val\s+\w+\s*:(?:[^,()<>]|<[^()]*>|\([^()]*\)|->)+,?\s*\)", "`value class` without `@JvmInline` does not compile for the JVM.", "`@JvmInline value class Name(val raw: T)`.", unless="-Xfull-value-classes", keep=lambda m, _: "@JvmInline" not in m[0])
rule("inline-class", {"1.5.0": "warn"}, KT, r"\binline\s+class\b", "`inline class` is the old spelling.", "`@JvmInline value class`.")
rule("builder-inference", {"2.3.20": "warn", "2.5.0": "error"}, KT, r"@BuilderInference\b", "`@BuilderInference` must not be used; the inference is automatic.", "Delete the annotation.")
rule("array-literal-outside-annotation", {"2.3.0": "error"}, KT, r"(?<![=!<>+\-*/])=\s*(?P<at>\[)[^\[\]{}]{0,400}\]|(?<=\()\s*\[[^\[\]{}]{0,400}\](?!\s*(?:in\b|=|->|:))", "Bracket literal outside an annotation.", "`arrayOf(..)` or `listOf(..)`.", unless="-Xcollection-literals", keep=outside_annotation)
rule("when-values-entries", {"1.9.0": "modernize"}, KT, r"\b[A-Z]\w*\.values\(\)|\benumValues<", "`Enum.values()` and `enumValues<T>()` build a new array on each call.", "`Enum.entries`, `enumEntries<T>()`.")

rule("readline", {"2.4.0": "warn"}, KT, r"(?<![.\w])readLine\(\)|\bkotlin\.io\.readLine\(\)", "`readLine()` is deprecated.", "`readln()` for `readLine()!!`, `readlnOrNull()` for `readLine()`.", keep=not_own)
rule("char-to-number", {"1.5.0": "warn"}, KT, r"'(?:[^'\\\n]|\\[^\n]{1,5})'\s*\.to(?:Int|Long|Byte|Short|Double|Float)\(\)", "`Char.toInt()` and its siblings are deprecated.", "`c.code` for the code, `c.digitToInt()` or `digitToIntOrNull()` for the digit.")
rule("char-to-int-var", {"1.5.0": "info"}, KT, r"\b(?:ch|char|c|chr|letter|symbol)\.to(?:Int|Long|Byte|Short)\(\)", "Perhaps a `Char` turned into a number.", "`c.code` or `c.digitToInt()` if it is a Char.")
rule("number-to-char", {"2.3.0": "error"}, KT, r"\.to(?:Double|Float|Long|Short|Byte)\(\)\.toChar\(\)", "`toChar()` exists on `Int` only.", "`Char(n.toInt())`, or `n.toInt().toChar()` to wrap around.")
rule("kotlin-io-tempfile", {"2.3.0": "error"}, KT, r"\bimport\s+kotlin\.io\.createTemp(?:File|Directory)\b|\bkotlin\.io\.createTemp(?:File|Directory)\(", "`kotlin.io.createTempFile` and `createTempDirectory` are gone.", "`kotlin.io.path.createTempFile` and `createTempDirectory`, which return a `Path`.")
rule("string-subsequence-named", {"2.3.0": "error"}, KT, r"\.subSequence\(\s*start\s*=", "`subSequence(start = .., end = ..)` is gone.", "`subSequence(startIndex = .., endIndex = ..)`.")
rule("append-obj", {"1.4.0": "warn", "2.5.0": "error"}, KT, r"\.append\(\s*obj\s*=", "`append(obj = ..)` names the parameter of a removed extension.", "`append(..)` without the name.")
rule("abstract-coroutine-context-key", {"2.4.0": "warn"}, KT, r"\bAbstractCoroutineContextKey\b|\bgetPolymorphicElement\b|\bminusPolymorphicKey\b", "Polymorphic coroutine context keys are deprecated.", "A plain `CoroutineContext.Key`.")
rule("uuid-parse-try-catch", {"2.4.0": "modernize"}, KT, r"\btry\s*\{[^{}]*\bUuid\.parse(?:HexDash|Hex)?\([^{}]*\}\s*catch", "try/catch around `Uuid.parse`.", "`Uuid.parseOrNull(..)`, `parseHexDashOrNull`, `parseHexOrNull`.")
rule("java-uuid", {"2.4.0": "info"}, KT, r"\bUUID\.randomUUID\(\)", "`java.util.UUID` away from a Java API.", "`kotlin.uuid.Uuid.random()`; keep `java.util.UUID` where a Java API takes one.")
rule("sorted-equality", {"2.4.0": "modernize"}, KT, r"(?<![\w.])(?P<a>\w+(?:\.\w+)*)\s*==\s*(?P=a)\.sorted(?:Descending)?\(\)|(?<![\w.])(?P<b>\w+(?:\.\w+)*)\.sorted(?:Descending)?\(\)\s*==\s*(?P=b)\b(?![.(\[])", "Comparison with a sorted copy.", "`xs.isSorted()`, `isSortedDescending()`.")
rule("sorted-zipwithnext", {"2.4.0": "modernize"}, KT, r"\bzipWithNext\(\)\s*\.all\s*\{[^}]*[<>]=[^}]*\}", "Hand-written sorted check.", "`xs.isSorted()`, `isSortedBy { }`, `isSortedDescending()`, `isSortedByDescending { }`, `isSortedWith(comparator)`.")
rule("distinct-size-check", {"2.4.20": "modernize"}, KT, r"\.(?:distinct|toSet)\(\)\.size\s*(?:==|!=|<=|>)\s*(?:\w+\.)?size\b|\bsize\s*==\s*[\w.]+\.(?:distinct|toSet)\(\)\.size\b|\.(?:distinct|toSet)\(\)\.size\s*(?:<=\s*1|<\s*2)\b", "Uniqueness or equality checked through the size of a copy.", "`xs.allDistinct()`, `xs.allEqual()`, with `@OptIn(ExperimentalStdlibApi::class)`.", experimental=True)
rule("test-eager-message", {"2.4.20": "modernize"}, KT, r"\bassert(?:True|False|Equals|NotEquals|Null|Same|NotSame|Contains|ContentEquals)\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*,\s*\"[^\"\n]*\$[^\"\n]*\"\s*\)", "The message is built even when the assertion passes.", 'Lazy message: `assertEquals(a, b) { "msg $x" }`, with `@OptIn(ExperimentalKotlinTestApi::class)`.', experimental=True, strings=True)
rule("legacy-case-api", {"1.5.0": "warn", "2.1.0": "error"}, KT, r"\.(?:toUpperCase|toLowerCase)\(\s*(?:[\w.]*\bLocale\b[\w.()]*|US|ROOT|ENGLISH)?\s*\)|\bString::(?:toUpperCase|toLowerCase)\b|\.appendln\(", "`toUpperCase()`, `toLowerCase()` and `appendln()` are gone.", "`uppercase()`, `lowercase()`, with the same locale if there is one; `appendLine()`.", keep=not_own)
rule("legacy-text-api", {"1.5.0": "warn"}, KT, r"\.(?:capitalize|decapitalize)\(\)|\bString::(?:capitalize|decapitalize)\b|\.sumBy(?:Double)?\s*[({]", "`capitalize()`, `decapitalize()` and `sumBy` are deprecated.", "`replaceFirstChar { it.titlecase() }`, `replaceFirstChar { it.lowercase() }`, `sumOf { }`.", keep=not_own)
rule("jvmoverloads", {"2.5.0": "info"}, KT, r"@JvmOverloads\b", "`@JvmOverloads` on a published API cannot record when a parameter was added.", '`@IntroducedAt("x.y")` on each parameter added later. In an application, keep `@JvmOverloads`.')
rule("tau", {"2.5.0": "modernize"}, KT, r"(?<![\w.])2(?:\.0)?\s*\*\s*(?:Math\.|kotlin\.math\.)?PI\b(?!\s*\.)|\bPI\s*\*\s*2(?:\.0)?(?![\w.])", "Hand-written full turn.", "`kotlin.math.TAU`.", keep=lambda m, text: not re.search(r"[/%]\s*(?:Math\.|kotlin\.math\.)?$", text[max(0, m.start() - 30) : m.start()]))

rule("global-scope", {"1.3.0": "modernize"}, KT, r"\bGlobalScope\s*\.\s*(?:launch|async|produce|actor|future|promise)\b", "`GlobalScope` work that nothing cancels or waits for.", "`coroutineScope { }`, or a `CoroutineScope` that its owner cancels.")
rule("run-catching-suspend", {"1.3.0": "modernize"}, KT, r"\brunCatching\s*\{[^{}]*\b(?:delay|await|awaitAll|joinAll|withContext|withTimeout|collect|emit)\s*(?:<[^<>]*>)?[({]", "`runCatching` round a suspend call swallows cancellation.", "`try { .. } catch (e: Exception) { currentCoroutineContext().ensureActive(); .. }`.")
rule("run-blocking-in-suspend", {"1.3.0": "modernize"}, KT, r"\bsuspend\s+fun\b[^\n={]*(?:=\s*|\{\s*)(?P<at>runBlocking)\b", "`runBlocking` in a suspend function blocks the thread.", "Make the call directly, or in `withContext(..) { }`.")
rule("async-await-at-once", {"1.3.0": "modernize"}, KT, r"(?<![.\w])async\s*(?:\([^()]*\))?\s*\{[^{}]*\}\s*\.await\(\)", "`async` awaited on the spot runs one after the other.", "Make the call directly, `withContext(IO) { }` where it had a dispatcher, or start them all and then `awaitAll()`.")
rule("stateflow-lost-update", {"1.5.0": "modernize"}, KT, r"\b(?P<f>\w+(?:\.\w+)*)\.value\s*=\s*(?P=f)\.value\s*(?:\.copy\(|[+\-*/])|\b\w+\.value\s*(?:[+\-*/]=|\+\+|--)", "A read and a write of `.value` lose an update made between them.", "`x.update { it + 1 }`, `x.update { it.copy(..) }`.", keep=lambda m, text: re.search(r"StateFlow|[Aa]tomic", text) and not re.search(rf"\b{re.search(r'(\w+)\.value', m[0])[1]}\b[^\n=]*=\s*(?:remember\w*\s*(?:\([^()\n]*\)\s*)?\{{\s*)?mutable\w*StateOf\b", text))
rule("filter-terminal", {"1.0.0": "modernize"}, KT, r"\.filter\s*\{[^{}]*\}\s*\.(?:(?:first|last|single|firstOrNull|lastOrNull|singleOrNull|count|any|none)\(\)|size\b(?!\s*\()|isNotEmpty\(\)|isEmpty\(\))", "A filtered copy built for one answer.", "`first { }`, `count { }`, `any { }`, `none { }`.")
rule("map-filternotnull", {"1.0.0": "modernize"}, KT, r"\.map\s*\{[^{}]*\}\s*\.filterNotNull\(\)", "Two passes and a copy.", "`mapNotNull { }`.")
rule("sorted-first", {"1.7.0": "modernize"}, KT, r"\.sorted(?:Descending)?\(\)\s*\.(?:first|last)(?:OrNull)?\(\)|\.sortedBy(?:Descending)?\s*\{[^{}]*\}\s*\.(?:first|last)(?:OrNull)?\(\)", "A sorted copy built for its first or last item.", "`min()`, `max()`, `minBy { }`, `maxBy { }`, with `OrNull` where the old form had it. Of equal items these take the first, where `last()` took the last, and one NaN makes `min()` NaN.")
rule("number-parse-catch", {"1.1.0": "modernize"}, KT, r"\btry\s*\{\s*[\w.]+\.to(?:Int|Long|Double|Float|Short|Byte)\(\)\s*\}\s*catch|\brunCatching\s*\{\s*[\w.]+\.to(?:Int|Long|Double|Float|Short|Byte)\(\)\s*\}\s*\.getOr(?:Null|Default|Else)\b", "An exception used to test whether text is a number.", "`s.toIntOrNull() ?: default`.")
rule("regex-in-lambda", {"1.0.0": "modernize"}, KT, r"\.(?:map|filter|filterNot|forEach|any|all|none|count|mapNotNull|flatMap|sumOf|firstOrNull|first|find|associate\w*|groupBy)\s*\{[^{}]*(?P<at>\bRegex\(\s*(?:" + LITERAL + r")|(?:" + LITERAL + r")\.toRegex\()", "A `Regex` compiled for each item.", "Keep it in a `val` outside.", strings=True)
rule("lines-first", {"1.0.0": "modernize"}, KT, r"\.(?:lines|readLines)\(\)\s*\.(?:asSequence\(\)|first\w*\s*[({]|take\(|any\s*\{)", "Every line read for a few of them.", "`lineSequence()` on text, `useLines { }` on a file.")
rule("hex-format", {"2.2.0": "modernize"}, KT, r"joinToString\(\s*(?:separator\s*=\s*)?\"[^\"]*\"\s*\)\s*\{[^{}]*\"%02[xX]\"\.format\(", "Hexadecimal by hand.", "`bytes.toHexString()`; for capitals or a separator, pass a `HexFormat { }`.", strings=True)
rule("mutable-state-boxed", {"1.0.0": "modernize"}, KT, r"\bmutableStateOf\(\s*-?\d+(?:[Lf]|\.\d+f?)?\s*\)", "Compose state that boxes a number.", "`mutableIntStateOf`, `mutableLongStateOf`, `mutableFloatStateOf`, `mutableDoubleStateOf`.")
rule("kapt", {"2.0.0": "modernize"}, BUILD | TOML, r"\bkotlin\(\s*\"kapt\"\s*\)|\bkapt\s*(?:\(|['\"])|['\"]kotlin-kapt['\"]|\borg\.jetbrains\.kotlin\.kapt\b", "kapt generates Java stubs before each run.", "The KSP plugin and `ksp(..)`, for each processor that supports it.", strings=True)
rule("elapsed-by-clock", {"1.9.0": "info"}, KT, r"\bSystem\.(?:currentTimeMillis|nanoTime)\(\)\s*-\s*\w+", "Perhaps a duration measured with a clock.", "`measureTime { }`, `measureTimedValue { }`, `TimeSource.Monotonic.markNow()`.")
rule("lazy-items-no-key", {"1.0.0": "info"}, KT, r"\bitems(?:Indexed)?\(\s*(?:items\s*=\s*)?[A-Za-z_][\w.]*\s*\)\s*\{", "Lazy list items without a key.", "`items(xs, key = { it.id })`, where items move, come in between or hold state.")
rule("collect-as-state", {"1.0.0": "info"}, KT, r"\.collectAsState\(", "Collects while the Android app is in the background.", "`collectAsStateWithLifecycle()` in an Android screen; keep it in common code and Glance.")
rule("java-base64", {"2.2.0": "info"}, KT, r"\bimport\s+java\.util\.Base64\b|\bBase64\.get(?:Url|Mime)?(?:En|De)coder\(\)", "The JDK's Base64.", "`kotlin.io.encoding.Base64`: `Base64.encode(b)`, `Base64.UrlSafe`.")
rule("delay-millis", {"1.6.0": "info"}, KT, r"\b(?:delay|withTimeout|withTimeoutOrNull|debounce|sample|WhileSubscribed)\(\s*\d[\d_]*L?\s*[),]", "Milliseconds as a bare number.", "`delay(1.seconds)`.")

rule("kotlinoptions", {"2.0.0": "warn", "2.2.0": "error"}, BUILD, r"\bkotlinOptions\b", "The `kotlinOptions` DSL is gone.", "`kotlin { compilerOptions { jvmTarget.set(JvmTarget.JVM_21); freeCompilerArgs.add(..) } }`.")
rule("testapi", {"2.3.0": "warn"}, BUILD, r"(?P<at>\btestApi\b\s*[('\"])|\b\w*Test\b[^{}\n]*\{[^{}]*(?:\bdependencies\s*\{[^{}]*)?(?P<at2>\bapi\s*[('\"])", "`api` dependencies in a test source set are deprecated.", "`testImplementation(..)`, or `implementation(..)` in a multiplatform test source set. To share test code on the JVM, Gradle test fixtures.")
rule("androidtarget", {"2.3.0": "warn"}, BUILD, r"\bandroidTarget\s*[({]", "`androidTarget` is deprecated, and fails with AGP 9 or later.", "The `com.android.kotlin.multiplatform.library` plugin and `android { }`.")
rule("kotlin-android-plugin", {"2.3.0": "info", "2.5.0": "warn"}, BUILD | TOML, r"kotlin\(\s*\"android\"\s*\)|org\.jetbrains\.kotlin\.android\b|['\"]kotlin-android['\"]", "The `kotlin-android` plugin is deprecated; AGP 9 and later bring Kotlin themselves.", "Update to AGP 9 or later and delete the plugin.", strings=True)
rule("kotlinartifacts", {"2.2.0": "warn", "2.3.0": "error"}, BUILD, r"\bkotlinArtifacts\b", "`kotlinArtifacts` is gone.", "The target's `binaries { framework { } }`.")
rule("target-hierarchy", {"2.4.0": "error"}, BUILD, r"\btargetHierarchy\b", "`targetHierarchy` is gone.", "Delete it: the default hierarchy template applies by itself. For a custom one, `applyHierarchyTemplate { }`.")
rule("with-java", {"2.5.0": "error"}, BUILD, r"\bwithJava\(\)", "`withJava()` is gone.", "Delete it: a JVM target compiles Java sources by default.")
rule("js-compiler-type", {"2.4.0": "warn", "2.6.0": "error"}, BUILD, r"\bjs\(\s*(?:[^()\n]*,\s*)?(?:IR|LEGACY|BOTH)\b|\bKotlinJsCompilerType\b", "The Kotlin/JS compiler type is no longer a choice.", "`js { }`.")
rule("compose-legacy-flags", {"2.0.20": "warn", "2.4.0": "error"}, BUILD, r"\b(?:generateFunctionKeyMetaClasses|enableIntrinsicRemember|enableNonSkippingGroupOptimization|enableStrongSkippingMode)\b|\bstabilityConfigurationFile\b|\bComposeFeatureFlag\.(?:StrongSkipping|IntrinsicRemember)\b", "Compose compiler option that is gone.", "Delete the feature switches, which are on by default (turn one off through `featureFlags`); `stabilityConfigurationFiles` for the file.")
rule("compose-default-flags", {"2.4.0": "warn", "2.5.0": "error"}, BUILD, r"\bComposeFeatureFlag\.(?:OptimizeNonSkippingGroups|PausableComposition)\b", "Compose feature flag that is on by default.", "Delete it.")
rule("abi-legacy-tasks", {"2.3.20": "warn"}, BUILD | PROPS, r"\b(?:check|update|dump)LegacyAbi\b", "Old names of the ABI validation tasks.", "`checkKotlinAbi`, `updateKotlinAbi`, `internalDumpKotlinAbi`.", strings=True)
rule("abi-legacy-dsl", {"2.4.0": "error"}, BUILD, r"\blegacyDump\s*\{|\bklib\s*\{\s*enabled\b|\bkeepUnsupportedTargets\b", "Old settings of `abiValidation { }`.", "Move what `legacyDump { }` holds one level up, delete `klib { enabled }`, and write `keepLocallyUnsupportedTargets`.")
rule("native-cachekind", {"2.3.20": "warn"}, PROPS | BUILD, r"\bkotlin\.native\.cacheKind\b", "`kotlin.native.cacheKind` has no effect.", "Delete it. For a cache bug, `disableNativeCache(..)` in the binary, with the reason and the issue.", strings=True)
rule("swift-export-dsl", {"2.5.0": "warn", "2.5.20": "error"}, BUILD, r"\bswiftExport\s*\{", "The `swiftExport { }` DSL is deprecated.", "`export { swift { } }`; `flattenPackage` becomes `rootPackage`.")
rule("npm-in-configuration", {"2.5.0": "warn"}, BUILD, r"\b(?:implementation|api|compileOnly|runtimeOnly)\s*\(?\s*(?:npm|devNpm|optionalNpm|peerNpm)\(|\b(?:devNpm|optionalNpm|peerNpm)\(", "npm dependency inside a Gradle configuration, or an old function name.", "Call `npm(..)`, `npmDev(..)`, `npmOptional(..)` or `npmPeer(..)` directly in `dependencies { }`.")
for name, names, since in (("dropped-native-target", "macosX64|tvosX64|watchosX64", "2.3.20"), ("watchos-arm32", "watchosArm32", "2.4.20")):
	rule(name, {since: "warn", "2.5.0": "error"}, BUILD, rf"\b(?:{names})\b", "Native target that no longer compiles.", "Delete it. The Apple silicon targets stay.")
rule("android-native-target", {"2.5.0": "warn"}, BUILD, r"\bandroidNative(?:Arm32|Arm64|X86|X64)\b", "Android NDK targets are deprecated, with removal planned.", "Plan without it.")
for since, names in (
	("2.2.0", r"incremental\.useClasspathSnapshot"),
	("2.3.0", r"mpp\.import\.enableKgpDependencyResolution|compiler\.preciseCompilationResultsBackup|compiler\.keepIncrementalCompilationCachesInMemory|mpp\.resourcesResolutionStrategy"),
	("2.3.20", r"mpp\.enableKotlinToolingMetadataArtifact|publishJvmEnvironmentAttribute|kmp\.isolated-projects\.support"),
	("2.5.0", r"compiler\.runViaBuildToolsApi"),
):
	rule(f"removed-gradle-properties-{since.replace('.', '-')}", {since: "warn"}, PROPS, rf"^\s*kotlin\.(?:{names})\s*[=:]", "Gradle property without effect.", "Delete it.")
rule("out-of-process-compiler", {"2.3.20": "warn", "2.4.0": "error"}, PROPS, r"^\s*kotlin\.compiler\.execution\.strategy\s*[=:]\s*out-of-process", "The out-of-process compiler is gone.", "Delete the property, or use `in-process`.")
rule("source-set-compiler-args", {"2.5.0": "warn"}, PROPS, r"^\s*kotlin\.mpp\.freeCompilerArgsForSourceSet\b", "Compiler arguments for a source set as a Gradle property are deprecated.", "`compilerOptions.freeCompilerArgs` in the build script.")
for name, number, stages in (
	("1-8", r"1\.[0-8]", {"2.2.0": "warn", "2.3.0": "error"}),
	("1-9", r"1\.9", {"2.2.0": "warn", "2.4.0": "error"}),
	("2-0", r"2\.0", {"2.3.0": "warn", "2.5.0": "error"}),
	("2-1", r"2\.1", {"2.4.0": "warn", "2.5.0": "error"}),
	("2-2", r"2\.2", {"2.5.0": "warn"}),
):
	rule(f"language-version-{name}", stages, BUILD | PROPS | XML, rf"-(?:language|api)-version[\"',= ]+{number}\b|\bKOTLIN_{number.replace(r'\.', '_')}\b|\b(?:languageVersion|apiVersion)\b\s*(?:=|\.set\()[^\n]*[\"']{number}[\"']|<(?:kotlin\.compiler\.)?(?:languageVersion|apiVersion)>\s*{number}\s*<", "Language or API version that the compiler drops.", "Delete the pin and fix what the default version reports.", strings=True)

rule("maven-no-extensions", {"2.3.20": "modernize"}, XML, r"<plugin>(?:(?!</plugin>)[\s\S])*?(?P<at><artifactId>kotlin-maven-plugin</artifactId>)(?:(?!</plugin>)[\s\S])*</plugin>", "`kotlin-maven-plugin` without extensions.", "`<extensions>true</extensions>`, then delete the listed Kotlin source roots and the `kotlin-stdlib` dependency.", keep=lambda m, text: not re.search(r"<extensions>\s*true\s*</extensions>", m[0]) and text.count("<pluginManagement>", 0, m.start()) == text.count("</pluginManagement>", 0, m.start()))
rule("maven-jpa-allopen", {"2.3.20": "info"}, XML, r"<artifactId>kotlin-maven-allopen</artifactId>", "`kotlin-maven-noarg` already brings all-open for JPA.", "Delete it if it was there only for JPA.")
rule("kotlin-script-mojo", {"2.4.0": "error"}, XML, r"KotlinScriptMojo|<artifactId>kotlin-maven-plugin</artifactId>(?:(?!</plugin>)[\s\S])*<goal>script</goal>", "The Maven plugin no longer runs scripts.", "Run the script with `kotlinr`.")

rule("js-default-hack", {"2.3.0": "modernize"}, KT, r"@JsName\(\s*\"default \"\s*\)", '`@JsName("default ")` as a default export.', "`@JsExport.Default`.", strings=True)
rule("wasm-exports", {"2.4.20": "error"}, KT | JS, r"\bwasmExports\.(?!memory\b)\w+", "`wasmExports` gives access to nothing but `memory`.", "Export the function with `@JsExport` and import it.")
rule("wasm-exports-memory", {"2.4.20": "warn"}, KT | JS, r"\bwasmExports\.memory\b", "`wasmExports.memory` is deprecated.", "`kotlin.wasm.unsafe.wasmMemory`.")


def blank(text):
	return re.sub(r"[^\n]", " ", text)


def views(text, ext):
	if ext in XML | PROPS | TOML:
		pattern = {".xml": r"<!--[\s\S]*?-->", ".properties": r"^[ \t]*[#!].*", ".toml": r"\"(?:\\.|[^\"\\\n])*\"|'[^'\n]*'|#.*"}[ext]
		plain = re.sub(pattern, lambda m: m[0] if m[0][0] in "\"'" else blank(m[0]), text, flags=re.MULTILINE)
		return plain, plain
	code = re.compile(r"""\"\"\"|"|'(?:\\.|[^'\\\n])*'|`[^`\n]*`|//[^\n]*|/\*|[{}]""")
	inside = {'"': re.compile(r'\\.|\$\{|"|\n'), '"""': re.compile(r'\$\{|"{3,}')}
	comments, strings, stack, at = [], [], [["{", 0]], 0
	while m := (inside.get(stack[-1][0]) or code).search(text, at):
		token, start, at = m[0], at, m.end()
		if stack[-1][0] != "{":
			if token[0] == "\\":
				strings.append((start, at))
				continue
			strings.append((start, m.start()))
			if token == "${":
				stack.append(["{", 0])
			else:
				stack.pop()
		elif token[0] == '"':
			stack.append([token, 0])
		elif token[0] == "'" and ext not in KT:
			strings.append((m.start() + 1, at - 1))
		elif token == "/*":
			depth = 1
			while depth and (edge := re.compile(r"/\*|\*/").search(text, at)):
				depth += -1 if edge[0] == "*/" else ext in KT
				at = edge.end()
			at = len(text) if depth else at
			comments.append((m.start(), at))
		elif token[0] == "/":
			comments.append((m.start(), at))
		elif token == "{":
			stack[-1][1] += 1
		elif token == "}":
			if stack[-1][1]:
				stack[-1][1] -= 1
			elif len(stack) > 1:
				stack.pop()

	def without(spans):
		parts, end = [], 0
		for start, stop in sorted(spans):
			parts += text[end:start], blank(text[start:stop])
			end = stop
		return "".join(parts) + text[end:]

	return without(comments), without(comments + strings)


def files(root):
	if root.is_file():
		yield root
		return
	for folder, dirs, names in root.walk():
		in_sources = "src" in folder.relative_to(root).parts or root.name == "src"
		dirs[:] = sorted(d for d in dirs if d not in ALWAYS_SKIP and (in_sources or d not in OUTPUT_DIRS))
		yield from (folder / name for name in sorted(names))


def severity(rule, target):
	reached = [s for s in rule["stages"] if s[0] <= target]
	later = [s for s in rule["stages"] if s not in reached]
	if reached:
		return reached[-1][2], reached[-1][1], f"{later[0][2]} from {later[0][1]}" if later else ""
	if later[0][2] in ("warn", "error"):
		return "upcoming", later[0][1], f"{later[0][2]} from {later[0][1]}"


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("paths", nargs="*", type=Path)
ap.add_argument("--target", type=version, default=NEWEST)
ap.add_argument("--min-severity", default="modernize", choices=LEVELS)
ap.add_argument("--include-experimental", action="store_true")
ap.add_argument("--strict", action="store_true")
ap.add_argument("--json", action="store_true")
ap.add_argument("--list-rules", action="store_true")
args = ap.parse_intermixed_args()
sys.stdout.reconfigure(encoding="utf-8")

active = [(r, *found) for r in RULES if (found := severity(r, args.target))]
if args.list_rules:
	for r, level, since, later in active:
		print(f"{r['id']}: {level} since {since}{f', {later}' if later and level != 'upcoming' else ''}{', experimental' if r['experimental'] else ''}\n    {r['message']}\n    -> {r['fix'].replace('\n', '\n       ')}")
	raise SystemExit(0)
if not args.paths:
	ap.error("no path given")
if missing := [str(p) for p in args.paths if not p.exists()]:
	ap.error(f"not found: {', '.join(missing)}")

exts = set().union(*(r["exts"] for r in RULES))
sources = {f: f.read_text(encoding="utf-8-sig", errors="replace") for root in args.paths for f in files(root) if f.suffix in exts}
if not sources:
	ap.error("no Kotlin or build file in the given paths")

flags = {r["unless"] for r in RULES if r["unless"] and any(r["unless"] in views(text, f.suffix)[0] for f, text in sources.items() if r["unless"] in text)}
findings = []
for f, source in sources.items():
	lines, (plain, code) = source.split("\n"), views(source, f.suffix)
	for r, level, since, later in active:
		if f.suffix not in r["exts"] or r["experimental"] and not args.include_experimental or r["unless"] in flags:
			continue
		text = plain if r["strings"] else code
		for m in r["rx"].finditer(text):
			if r["keep"] and not r["keep"](m, text):
				continue
			start = next((m.start(g) for g, hit in m.groupdict().items() if g.startswith("at") and hit), m.start() + len(m[0]) - len(m[0].lstrip()))
			line = text.count("\n", 0, start) + 1
			findings.append({"file": str(f), "line": line, "rule": r["id"], "severity": level, "since": since, "later": later, "message": r["message"], "fix": r["fix"], "snippet": lines[line - 1].strip()[:160]})

shown = [x for x in findings if LEVELS.index(x["severity"]) >= LEVELS.index(args.min_severity)]
shown.sort(key=lambda x: (-LEVELS.index(x["severity"]), x["file"], x["line"]))
if args.json:
	print(json.dumps(shown, indent=2, ensure_ascii=False))
else:
	for x in shown:
		note = x["later"] if x["severity"] == "upcoming" else f"since {x['since']}{f', {x["later"]}' if x['later'] else ''}"
		print(f"{x['file']}:{x['line']}: {x['severity']} {x['rule']} ({note})\n    {x['snippet']}\n    {x['message']}\n    -> {x['fix'].replace('\n', '\n       ')}")
	counts = ", ".join(f"{sum(x['severity'] == level for x in findings)} {level}" for level in reversed(LEVELS))
	print(f"{len(sources)} files scanned: {counts}")
bar = LEVELS.index("upcoming" if args.strict else "error")
raise SystemExit(any(LEVELS.index(x["severity"]) >= bar for x in findings))

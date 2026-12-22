"""The check bar of scan_kotlin_antipatterns.py and check_python.py: `uv run selfcheck.py [name part]`. It needs ruff.

Each case writes files to a fresh folder, runs the script on them as a user would and compares what it reports.
Each text of a `hit` must fire its rule, and no text of a `miss` may. Exit 0 only when every case passes and every Kotlin
rule has a hit.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json, os, subprocess, sys, tempfile

SCANNER, PYTHON = (Path(__file__).with_name(f"{name}.py") for name in ("scan_kotlin_antipatterns", "check_python"))
HIT, MISS, CASES = {}, {}, []


def scan(files, *args, env=None, script=SCANNER):
	with tempfile.TemporaryDirectory(prefix="kotlin-scan-") as tmp:
		for name, text in files.items():
			path = Path(tmp, name)
			path.parent.mkdir(parents=True, exist_ok=True)
			path.write_bytes(text if isinstance(text, bytes) else text.encode())
		r = subprocess.run([sys.executable, str(script), *(a.replace("{}", tmp) for a in args)], capture_output=True, env=os.environ | (env or {}), timeout=30, check=False)
	out, err = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
	assert "Traceback" not in err, err[-400:]
	return r.returncode, out, err


def found(files, *args):
	_, out, _ = scan(files, "{}", "--json", "--min-severity", "info", "--include-experimental", *args)
	return [(x["rule"], x["severity"], x["line"]) for x in json.loads(out)]


def hit(rule, file, *texts):
	HIT.setdefault(rule, []).extend((file, text) for text in texts)


def miss(rule, file, *texts):
	MISS.setdefault(rule, []).extend((file, text) for text in texts)


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def same(got, want):
	assert got == want, f"got {got}, want {want}"


hit("context-receivers", "a.kt", "context(Logger)\nfun f() {}", "context(Logger, Db)\n@Composable\nprivate suspend fun f() {}")
miss("context-receivers", "a.kt", "context(logger: Logger)\nfun f() {}", "val f: context(Logger) () -> Unit = {}", "fun g() = context(logger) { f() }")
hit(
	"backing-property",
	"a.kt",
	"private val _x = MutableStateFlow(0)\nval x: StateFlow<Int> = _x.asStateFlow()",
	"private val _x = MutableStateFlow(0)\nval x = _x.asStateFlow()",
	"private val _x = mutableListOf<Int>()\noverride val x: List<Int> get() = _x",
	"private val _x = mutableListOf<Int>()\nval x: List<Int>\n\tget() = _x",
	"private val _x = mutableListOf<Int>()\nval x: List<Int> get() { return _x }",
	"private val _x = MutableStateFlow(0)\nprivate val _y = MutableStateFlow(0)\n\nval x = _x.asStateFlow() // public",
	"open class A\nclass B : A() {\n\tprivate val _x = mutableListOf<Int>()\n\toverride val x: List<Int> get() = _x;\n}",
	"open class B : A() {\n\tprivate val _x = mutableListOf<Int>()\n\tfinal override val x: List<Int> get() = _x\n}",
)
miss(
	"backing-property",
	"a.kt",
	"private val _x = mutableListOf<Int>()\nval x: List<Int> get() = _x.sorted()",
	"private val _x = mutableListOf<Int>()\nval x: List<Int> get() = _x.asReversed()",
	"private val _x by lazy { a = 1 }\nval x: Int get() = _x",
	"private val _x = mutableListOf<Int>()\nopen val x: List<Int> get() = _x",
	"open class B : A() {\n\tprivate val _x = mutableListOf<Int>()\n\toverride val x: List<Int> get() = _x\n}",
	"val x: List<Int>\n\tfield = mutableListOf()",
	"private var _x: Icon? = null\nval x: Icon get() = _x!!",
)
hit("return-in-expression-body", "a.kt", "fun f(s: String) = s.toIntOrNull() ?: return -1", "fun f(s: String = g(1)) = s.toIntOrNull() ?: return -1", "fun f(\n\ts: String,\n) = s.toIntOrNull() ?: return -1", "fun f(x: Int?) = x\n\t?: return 1", "fun f(x: Int?) =\n\tx ?: return 1")
miss("return-in-expression-body", "a.kt", "fun f(s: String): Int = s.toIntOrNull() ?: return -1", 'fun f() = "return"', "fun f() = xs.forEach { return@forEach }", "fun f(a: Int = 1) {\n\treturn\n}", "fun f(xs: List<Int>) = xs.map(fun(i: Int): Int { return i })", "fun f() = object : Y { override fun g(): Int { return 1 } }", "fun f() = 1; fun g(): Int { return 2 }", "fun f() = g()\nfun g(): Int {\n\treturn 2\n}")
hit("javaclass-reference", "a.kt", "val c = o::javaClass")
miss("javaclass-reference", "a.kt", "val c = o.javaClass", "val c = O::class.java")
hit("suppress-deprecation-file", "a.kt", '@file:Suppress("DEPRECATION")')
miss("suppress-deprecation-file", "a.kt", '@file:Suppress("UNUSED")')
hit("value-class-no-jvminline", "a.kt", "value class Id(val raw: Long)", "@Serializable\nvalue class Id(private val raw: Long)", "value class Id(\n\tval raw: Long,\n)", "value class Id<T : Comparable<T>>(val raw: T)", "value class Id private constructor(val raw: Map<A, B>)", 'value class Id(@SerialName("a") val raw: () -> Unit)')
hit("inline-class", "a.kt", "inline class Id(val raw: Long)")
miss("inline-class", "a.kt", "inline fun <reified T> f() = T::class")
miss("value-class-no-jvminline", "a.kt", "@JvmInline value class Id(val raw: Long)", "@JvmInline\n@Serializable\n@Parcelize\nvalue class Id(val raw: Long)", "expect value class Id(val raw: Long)")
hit("builder-inference", "a.kt", "fun f(@BuilderInference b: () -> Unit) {}")
miss("builder-inference", "a.kt", "fun f(b: () -> Unit) {}")
hit("array-literal-outside-annotation", "a.kt", 'val a = ["x"]', 'val r = Roles(["x", "y"])', 'val a = [\n\t"x",\n]', "class A(val x: Array<Int> = [1])")
miss(
	"array-literal-outside-annotation",
	"a.kt",
	'@Query(\n\tvalue = ["x"]\n)\nfun f() {}',
	'@Roles(["x"])\nfun f() {}',
	'annotation class Roles(\n\tval v: Array<String> = ["x"]\n)',
	'@A(\n\tb = B(names = ["x"])\n)\nfun f() {}',
	"val [a, b] = user",
	"for ([a, b] in users) {}",
	"val a = b[0]",
	"if (a == [1]) {}",
)
hit("when-values-entries", "a.kt", "val a = Color.values()", "val a = enumValues<Color>()")
miss("when-values-entries", "a.kt", "val a = Color.entries", "val a = map.values")
hit("readline", "a.kt", "val a = readLine()!!", "val a = kotlin.io.readLine()", 'println("${readLine()}")', 'println("${xs.map { "${it} ${readLine()}" }}")')
miss("readline", "a.kt", "val a = readln()", "val a = reader.readLine()", "fun readLine() = 1\nval a = readLine()", 'val a = "call readLine() here"', 'val a = "${xs.map { "$it readLine()" }}"')
hit("char-to-number", "a.kt", "val a = 'a'.toInt()", "val a = '\\n'.toInt()", "val a = '\\u0041'.toLong()")
miss("char-to-number", "a.kt", "val a = 'a'.code", 'val a = "a".toInt()')
hit("char-to-int-var", "a.kt", "val a = c.toInt()")
miss("char-to-int-var", "a.kt", "val a = count.toInt()")
hit("number-to-char", "a.kt", "val a = n.toLong().toChar()")
miss("number-to-char", "a.kt", "val a = n.toInt().toChar()")
hit("kotlin-io-tempfile", "a.kt", "import kotlin.io.createTempFile", 'val f = kotlin.io.createTempDirectory("a")')
miss("kotlin-io-tempfile", "a.kt", "import kotlin.io.path.createTempFile")
hit("string-subsequence-named", "a.kt", "s.subSequence(start = 0, end = 1)")
miss("string-subsequence-named", "a.kt", "s.subSequence(startIndex = 0, endIndex = 1)")
hit("append-obj", "a.kt", "sb.append(obj = x)")
miss("append-obj", "a.kt", "sb.append(x)")
hit("abstract-coroutine-context-key", "a.kt", "object Key : AbstractCoroutineContextKey<A, B>(A, { it as? B })")
miss("abstract-coroutine-context-key", "a.kt", "companion object Key : CoroutineContext.Key<A>")
hit("uuid-parse-try-catch", "a.kt", "val a = try {\n\tUuid.parse(s)\n} catch (e: Exception) { null }")
miss("uuid-parse-try-catch", "a.kt", "val a = Uuid.parseOrNull(s)")
hit("java-uuid", "a.kt", "val a = UUID.randomUUID()")
miss("java-uuid", "a.kt", "val a = Uuid.random()")
hit("sorted-equality", "a.kt", "val a = xs == xs.sorted()", "val a = xs.sorted() == xs", "val a = u.xs == u.xs.sortedDescending()")
miss("sorted-equality", "a.kt", "val a = xs == ys.sorted()", "val a = b.xs == xs.sorted()", "val a = xs.sorted() == xs.reversed()")
hit("sorted-zipwithnext", "a.kt", "xs.zipWithNext().all { (a, b) -> a <= b }", "xs.zipWithNext().all { (a, b) -> a.age >= b.age }")
miss("sorted-zipwithnext", "a.kt", "xs.zipWithNext().all { (a, b) -> a < b }", "xs.zipWithNext().map { (a, b) -> b - a }")
hit("distinct-size-check", "a.kt", "xs.distinct().size == xs.size", "xs.toSet().size <= 1", "xs.size == xs.toSet().size")
miss("distinct-size-check", "a.kt", "xs.distinct().size == 12")
hit("test-eager-message", "a.kt", 'assertEquals(a, b, "bad: $c")')
miss("test-eager-message", "a.kt", 'assertEquals(a, b, "bad")', 'assertEquals(a, b) { "bad: $c" }')
hit("legacy-case-api", "a.kt", "s.toUpperCase()", 'println("${s.toLowerCase()}")', 'sb.appendln("x")', "s.toLowerCase(Locale.ROOT)", "xs.map(String::toUpperCase)")
miss("legacy-case-api", "a.kt", "s.uppercase()", "Character.toLowerCase(c)", "fun String.toUpperCase() = uppercase()\nval a = s.toUpperCase()")
hit("legacy-text-api", "a.kt", "s.capitalize()", "xs.map(String::capitalize)", "xs.sumBy { it.n }")
miss("legacy-text-api", "a.kt", "xs.sumOf { it.n }", "private fun String.capitalize() = replaceFirstChar { it.titlecase() }\nval a = s.capitalize()", "fun <T> List<T>.sumBy(f: (T) -> Int) = 1\nval a = xs.sumBy { 1 }")
hit("jvmoverloads", "a.kt", "@JvmOverloads fun f(a: Int = 1) {}")
miss("jvmoverloads", "a.kt", '@IntroducedAt("1.1") a: Int = 1')
hit("tau", "a.kt", "val a = 2 * PI * r", "val a = Math.PI * 2")
miss("tau", "a.kt", "val a = 12 * PI", "val a = PI / 2", "val a = PI * 25", "val a = x / 2 * Math.PI", "val a = x / PI * 2", "val a = x % 2 * PI")
hit("global-scope", "a.kt", "GlobalScope.launch { }")
miss("global-scope", "a.kt", "scope.launch { }", "GlobalScope.toString()")
hit("run-catching-suspend", "a.kt", "runCatching { delay(1) }", "runCatching {\n\tapi.x().await()\n}", "runCatching { withContext(IO) { a } }")
miss("run-catching-suspend", "a.kt", "runCatching { s.toInt() }", "runCatching { s.toInt() }.also { delay(1) }")
hit("run-blocking-in-suspend", "a.kt", "suspend fun f() = runBlocking { }", "suspend fun f(): Int {\n\trunBlocking { }\n}")
miss("run-blocking-in-suspend", "a.kt", "fun main() = runBlocking { }", "suspend fun f() = g()\nfun h() = runBlocking { }")
hit("async-await-at-once", "a.kt", "async { f() }.await()", "xs.map { async(IO) { g(it) }.await() }")
miss("async-await-at-once", "a.kt", "externalScope.async { f() }.await()", "xs.map { async { g(it) } }.awaitAll()")
FLOW = "val s = MutableStateFlow(0)\n"
hit("stateflow-lost-update", "a.kt", *(FLOW + x for x in ("s.value = s.value.copy(a = 1)", "s.value = s.value + 1", "s.value++", "s.value += 1", "vm.s.value = vm.s.value + 1")))
miss("stateflow-lost-update", "a.kt", *(FLOW + x for x in ("s.value = other.value.copy()", "s.update { it.copy() }", "s.value = 1")), "val n = mutableIntStateOf(0)\nn.value += 1", FLOW + "val n = mutableStateOf(1)\nvm.n.value++", FLOW + "val n = remember { mutableStateOf(1) }\nn.value = n.value + 1")
hit("filter-terminal", "a.kt", "xs.filter { it > 1 }.first()", "xs.filter { it.a }.size", "xs.filter { it > 1 }\n\t.isEmpty()")
miss("filter-terminal", "a.kt", "xs.first { it > 1 }", "xs.filter { it > 1 }.first { it < 9 }", "xs.filter { a }.map { b }")
hit("map-filternotnull", "a.kt", "xs.map { it.a }.filterNotNull()")
miss("map-filternotnull", "a.kt", "xs.mapNotNull { it.a }")
hit("sorted-first", "a.kt", "xs.sorted().first()", "xs.sortedByDescending { it.n }.firstOrNull()")
miss("sorted-first", "a.kt", "xs.sorted().take(3)", "xs.min()", "xs.sorted().first { it > 1 }")
hit("number-parse-catch", "a.kt", "try { s.toInt() } catch (e: Exception) { 0 }", "runCatching { it.toInt() }.getOrNull()")
miss("number-parse-catch", "a.kt", "runCatching { args[0].toInt() }.getOrDefault(1)", "try { xs.first().toInt() } catch (e: Exception) { 0 }", "s.toIntOrNull()", "try { f() } catch (e: Exception) { }")
hit("regex-in-lambda", "a.kt", 'xs.map { Regex("a").replace(it, "") }', 'xs.count { it.matches("a".toRegex()) }', 'xs.any { Regex("""^\\d{2}$""").matches(it) }', 'xs.any { Regex("^a$").matches(it) }')
miss("regex-in-lambda", "a.kt", 'xs.filter { Regex("\\\\b${Regex.escape(it)}").containsMatchIn(t) }', 'xs.filter { t.contains("^$it".toRegex()) }', 'xs.map { Regex("""a$it""").find(t) }', "xs.map { Regex(it) }", 'val r = Regex("a")\nxs.map { r.replace(it, "") }', 'xs.map { it }.size; Regex("a")')
hit("lines-first", "a.kt", "text.lines().first()", "p.readLines().take(3)", 'f.readLines().any { it == "" }')
miss("lines-first", "a.kt", "text.lineSequence().first()", "p.useLines { it.first() }", "text.lines().map { }")
hit("hex-format", "a.kt", 'b.joinToString("") { "%02x".format(it) }')
miss("hex-format", "a.kt", "b.toHexString()", 'b.joinToString("") { "%03d".format(it) }')
hit("mutable-state-boxed", "a.kt", "mutableStateOf(0)", "mutableStateOf(1f)", "mutableStateOf(-0.5)", "mutableStateOf(1L)")
miss("mutable-state-boxed", "a.kt", "mutableIntStateOf(0)", 'mutableStateOf("")', "mutableStateOf<Int?>(0)")
hit("kapt", "build.gradle.kts", 'kotlin("kapt")', "kapt(libs.room.compiler)")
hit("kapt", "build.gradle", "kapt 'a:b:1'", "apply plugin: 'kotlin-kapt'")
hit("kapt", "libs.versions.toml", 'kapt = { id = "org.jetbrains.kotlin.kapt" }')
miss("kapt", "build.gradle.kts", "ksp(libs.room.compiler)")
hit("elapsed-by-clock", "a.kt", "val d = System.currentTimeMillis() - start")
miss("elapsed-by-clock", "a.kt", "measureTime { }", "val a = System.currentTimeMillis()")
hit("lazy-items-no-key", "a.kt", "items(notes) { NoteRow(it) }")
miss("lazy-items-no-key", "a.kt", "items(notes, key = { it.id }) { }")
hit("collect-as-state", "a.kt", "vm.state.collectAsState()")
miss("collect-as-state", "a.kt", "vm.state.collectAsStateWithLifecycle()")
hit("java-base64", "a.kt", "Base64.getEncoder().encodeToString(b)", "import java.util.Base64")
miss("java-base64", "a.kt", "Base64.encode(b)")
hit("delay-millis", "a.kt", "delay(1000)", "withTimeout(5_000L) { }", "SharingStarted.WhileSubscribed(5_000)")
miss("delay-millis", "a.kt", "delay(1.seconds)", "delay(ms)")
hit("kotlinoptions", "build.gradle.kts", 'kotlinOptions { jvmTarget = "21" }')
miss("kotlinoptions", "build.gradle.kts", "compilerOptions { }", 'val note = "no kotlinOptions here"')
hit("testapi", "build.gradle", "testApi 'x'")
hit("testapi", "build.gradle.kts", 'testApi("x")', 'kotlin {\n\tsourceSets {\n\t\tcommonTest.dependencies {\n\t\t\tapi("x")\n\t\t}\n\t}\n}', 'val jvmTest by getting {\n\tdependencies {\n\t\tapi("x")\n\t}\n}')
miss("testapi", "build.gradle.kts", 'commonTest.dependencies {\n\timplementation("x")\n}\ncommonMain.dependencies {\n\tapi("x")\n}')
hit("androidtarget", "build.gradle.kts", "androidTarget { }")
miss("androidtarget", "build.gradle.kts", "android { }")
hit("kotlin-android-plugin", "build.gradle.kts", 'kotlin("android")', 'id("org.jetbrains.kotlin.android")')
hit("kotlin-android-plugin", "build.gradle", "apply plugin: 'kotlin-android'")
hit("kotlin-android-plugin", "libs.versions.toml", 'android = { id = "org.jetbrains.kotlin.android", version = "2.5.0" }')
miss("kotlin-android-plugin", "build.gradle.kts", 'kotlin("jvm")')
hit("kotlinartifacts", "build.gradle.kts", "kotlinArtifacts { }")
miss("kotlinartifacts", "build.gradle.kts", "binaries { }")
hit("target-hierarchy", "build.gradle.kts", "targetHierarchy.default()")
miss("target-hierarchy", "build.gradle.kts", "applyDefaultHierarchyTemplate()")
hit("with-java", "build.gradle.kts", "jvm { withJava() }")
miss("with-java", "build.gradle.kts", "jvm { }")
hit("js-compiler-type", "build.gradle.kts", "js(IR) { }", 'js("web", IR)')
miss("js-compiler-type", "build.gradle.kts", "js { }")
hit("compose-legacy-flags", "build.gradle.kts", "enableStrongSkippingMode.set(true)", "stabilityConfigurationFile.set(f)", "ComposeFeatureFlag.StrongSkipping")
miss("compose-legacy-flags", "build.gradle.kts", "stabilityConfigurationFiles.add(f)")
hit("compose-default-flags", "build.gradle.kts", "ComposeFeatureFlag.PausableComposition")
miss("compose-default-flags", "build.gradle.kts", "featureFlags.add(x)")
hit("abi-legacy-tasks", "build.gradle", "dependsOn 'checkLegacyAbi'")
miss("abi-legacy-tasks", "build.gradle", "dependsOn 'checkKotlinAbi'")
hit("abi-legacy-dsl", "build.gradle.kts", "abiValidation { legacyDump { } }", "abiValidation { klib { enabled = true } }", "abiValidation { klib { keepUnsupportedTargets = true } }")
miss("abi-legacy-dsl", "build.gradle.kts", "abiValidation { }")
hit("native-cachekind", "gradle.properties", "kotlin.native.cacheKind=none")
miss("native-cachekind", "gradle.properties", "# kotlin.native.cacheKind=none")
hit("swift-export-dsl", "build.gradle.kts", "swiftExport { }")
miss("swift-export-dsl", "build.gradle.kts", "export { swift { } }")
hit("npm-in-configuration", "build.gradle", "implementation npm('a', '1')")
hit("npm-in-configuration", "build.gradle.kts", 'implementation(npm("a", "1"))', 'devNpm("a", "1")')
miss("npm-in-configuration", "build.gradle.kts", 'npm("a", "1")\nnpmDev("b", "1")')
hit("dropped-native-target", "build.gradle.kts", "macosX64()")
hit("watchos-arm32", "build.gradle.kts", "watchosArm32()")
miss("watchos-arm32", "build.gradle.kts", "watchosArm64()")
miss("dropped-native-target", "build.gradle.kts", "macosArm64()")
hit("android-native-target", "build.gradle.kts", "androidNativeArm64()")
miss("android-native-target", "build.gradle.kts", "linuxArm64()")
hit("removed-gradle-properties-2-2-0", "gradle.properties", "kotlin.incremental.useClasspathSnapshot=true")
hit("removed-gradle-properties-2-3-0", "gradle.properties", "kotlin.mpp.import.enableKgpDependencyResolution=true")
hit("removed-gradle-properties-2-3-20", "gradle.properties", "kotlin.publishJvmEnvironmentAttribute=false")
hit("removed-gradle-properties-2-5-0", "gradle.properties", "kotlin.compiler.runViaBuildToolsApi=true")
miss("removed-gradle-properties-2-3-20", "gradle.properties", "kotlin.code.style=official")
hit("out-of-process-compiler", "gradle.properties", "kotlin.compiler.execution.strategy=out-of-process")
miss("out-of-process-compiler", "gradle.properties", "kotlin.compiler.execution.strategy=in-process")
hit("source-set-compiler-args", "gradle.properties", "kotlin.mpp.freeCompilerArgsForSourceSet.commonMain=-Xa")
miss("source-set-compiler-args", "gradle.properties", "kotlin.mpp.x=1")
hit("language-version-1-8", "build.gradle.kts", "languageVersion.set(KotlinVersion.KOTLIN_1_8)")
hit("language-version-1-9", "build.gradle.kts", 'languageVersion = "1.9"', 'freeCompilerArgs.addAll("-language-version", "1.9")')
hit("language-version-2-0", "gradle.properties", "kotlin.args=-language-version=2.0")
hit("language-version-2-1", "pom.xml", "<languageVersion>2.1</languageVersion>", "<apiVersion>2.1</apiVersion>", "<kotlin.compiler.languageVersion>2.1</kotlin.compiler.languageVersion>")
hit("language-version-2-2", "build.gradle.kts", "apiVersion.set(KotlinVersion.KOTLIN_2_2)")
miss("language-version-2-2", "build.gradle.kts", "languageVersion.set(JavaLanguageVersion.of(21))", 'version = "2.2"')
PLUGIN = "<plugin>\n<artifactId>kotlin-maven-plugin</artifactId>\n{}\n</plugin>"
hit("maven-no-extensions", "pom.xml", PLUGIN.format("<version>1</version>"), PLUGIN.format("<!-- <extensions>true</extensions> -->"))
miss("maven-no-extensions", "pom.xml", PLUGIN.format("<extensions>true</extensions>"), "<plugin>\n<extensions>true</extensions>\n<artifactId>kotlin-maven-plugin</artifactId>\n</plugin>", f"<pluginManagement>{PLUGIN.format('<version>1</version>')}</pluginManagement>")
hit("maven-jpa-allopen", "pom.xml", "<artifactId>kotlin-maven-allopen</artifactId>")
miss("maven-jpa-allopen", "pom.xml", "<artifactId>kotlin-maven-noarg</artifactId>")
hit("kotlin-script-mojo", "pom.xml", PLUGIN.format("<goal>script</goal>"))
miss("kotlin-script-mojo", "pom.xml", PLUGIN.format("<goal>compile</goal>"))
hit("js-default-hack", "a.kt", '@JsName("default ") class A')
miss("js-default-hack", "a.kt", "@JsExport.Default class A")
hit("wasm-exports", "a.mjs", "wasmExports.run()")
miss("wasm-exports", "a.mjs", "wasmExports.memory")
hit("wasm-exports-memory", "a.mjs", "wasmExports.memory")


def rules():
	return [line.split(":")[0] for line in scan({}, "--list-rules")[1].splitlines() if line and line[0] != " "]


@case
def every_rule_has_a_case():
	same(sorted(HIT), sorted(rules()))


@case
def severity_follows_the_target():
	text = {"a.kt": "val a = o::javaClass\nval b = x.toUpperCase()", "b.gradle.kts": 'languageVersion = "2.1"'}
	want = {
		"2.3.21": [("legacy-case-api", "error"), ("javaclass-reference", "upcoming"), ("language-version-2-1", "upcoming")],
		"2.4.21": [("legacy-case-api", "error"), ("language-version-2-1", "warn"), ("javaclass-reference", "upcoming")],
		"2.5.0-RC2": [("legacy-case-api", "error"), ("language-version-2-1", "error"), ("javaclass-reference", "warn")],
	}
	for target, expected in want.items():
		same([x[:2] for x in found(text, "--target", target)], expected)


@case
def a_form_the_target_lacks_is_not_suggested():
	same(found({"a.kt": "val a = xs == xs.sorted()"}, "--target", "2.3.21"), [])


@case
def upcoming_shows_by_default_and_strict_fails_on_it():
	text = {"a.kt": "val a = o::javaClass"}
	code, out, _ = scan(text, "{}", "--target", "2.4.21")
	assert "upcoming javaclass-reference" in out and code == 0, (code, out)
	same(scan(text, "{}", "--target", "2.4.21", "--strict")[0], 1)


@case
def errors_exit_1_and_warnings_0():
	same(scan({"a.kt": "x.toUpperCase()"}, "{}")[0], 1)
	same(scan({"a.kt": "readLine()"}, "{}")[0], 0)
	same(scan({"a.kt": "val a = 1"}, "{}")[0], 0)


@case
def nothing_scanned_exits_2():
	same(scan({"a.txt": "x"}, "{}")[0], 2)
	same(scan({"a.kt": "val a = 1"}, "{}/nowhere")[0], 2)
	same(scan({"a.kt": "val a = 1"}, "{}", "--target", "latest")[0], 2)


@case
def a_parent_folder_named_build_is_scanned():
	same(len(found({"build/app/a.kt": "readLine()"}, "{}/build/app")), 1)


@case
def output_folders_are_skipped_but_packages_are_not():
	text = {"build/a.kt": "readLine()", "node_modules/a.kt": "readLine()", "app/src/main/kotlin/build/a.kt": "readLine()"}
	same(len(found(text)), 1)


@case
def comments_are_skipped():
	text = '/* readLine()\n/* nested */ readLine()\n*/\nval a = 1 // readLine()\n/**\nreadLine()\n*/\nval u = "https://x"; val b = readLine()'
	same(found({"a.kt": text}), [("readline", "warn", 8)])


@case
def the_line_is_the_one_of_the_form():
	same(found({"a.kt": "\n@Serializable\nvalue class Id(val raw: Long)"}), [("value-class-no-jvminline", "error", 3)])
	same(found({"a.kt": "fun f(\n\tx: Int?,\n) = x\n\t?: return 1"}), [("return-in-expression-body", "error", 4)])
	same(found({"a.gradle.kts": 'commonTest.dependencies {\n\timplementation("x")\n\tapi("x")\n}'}), [("testapi", "warn", 3)])


@case
def a_compiler_flag_in_the_build_switches_its_rule_off():
	build = {"build.gradle.kts": 'freeCompilerArgs.add("-Xcollection-literals")'}
	same(found({"a.kt": "val a = [1]"} | build), [])
	same(len(found({"a.kt": "val a = [1]", "build.gradle.kts": '// freeCompilerArgs.add("-Xcollection-literals")'})), 1)


@case
def without_a_target_a_later_error_is_still_a_warning():
	same(found({"a.gradle.kts": "js(IR) { }"}), [("js-compiler-type", "warn", 1)])


@case
def long_annotated_files_scan_in_time():
	fields = "\n".join(f'\t@Inject @Named("k{i}") lateinit var a{i}: String' for i in range(2000))
	queries = ", ".join(f'@Query("a{i}") a{i}: String' for i in range(200))
	same(found({"a.kt": f"class Vm {{\n{fields}\n}}\n", "b.kt": f'@GET("x") suspend fun f({queries}): String\n', "c.kt": "val a = [" + ", ".join(["f(1)"] * 60) + "]"})[:1], [("array-literal-outside-annotation", "error", 1)])


@case
def experimental_only_on_request():
	text = {"a.kt": "xs.distinct().size == xs.size"}
	same(json.loads(scan(text, "{}", "--json", "--min-severity", "info")[1]), [])


@case
def output_survives_a_legacy_code_page():
	code, out, err = scan({"a.kt": 'val s = "音楽 →"; readLine()'}, "{}", env={"PYTHONIOENCODING": "cp1252"})
	assert code == 0 and "音楽" in out, (code, err[-300:])


PY_HIT = {
	"annotation": ["def f(a: int): ...", "def f(*a: int): ...", "def f() -> int: ...", "x: int = 1"],
	"docstring": ['def f():\n\t"doc"', 'class A:\n\t"doc"'],
	"sqlite3-with": ["import sqlite3\nwith sqlite3.connect(p) as c:\n\tc.execute(q)"],
	"not-awaited": ["async def f(): ...\nasync def g():\n\tf()", "class A:\n\tasync def f(self): ...\n\tasync def g(self):\n\t\tself.f()"],
	"unguarded-processes": ["from concurrent.futures import ProcessPoolExecutor\nwith ProcessPoolExecutor() as p:\n\tp.map(f, xs)", "import multiprocessing as mp\ndef g():\n\tmp.Pool()\ndef h():\n\tg()\nh()", "import logging\nfrom concurrent import futures\nlog = logging.getLogger(__name__)\nwith futures.ProcessPoolExecutor() as p:\n\tp.map(f, xs)"],
	"script-header": ["# /// script\n# ///"],
	"B006": ["def f(a=[]): ..."],
	"B023": ["fs = []\nfor i in range(3):\n\tfs.append(lambda: i)"],
	"B909": ["d = {}\nfor k in d:\n\td.pop(k)"],
	"RUF069": ["x = 1\ny = x == 0.3"],
	"PLW1514": ["from pathlib import Path\nPath('a').read_text()"],
	"B905": ["for a, b in zip(xs, ys): ..."],
	"PLW1510": ["import subprocess\nsubprocess.run(['a'])"],
	"S602": ["import subprocess\nsubprocess.run('a' + b, shell=True, check=True)"],
	"S608": ["c.execute(f'select * from t where a = {x}')"],
	"RUF006": ["import asyncio\nasync def f():\n\tasyncio.create_task(g())"],
	"ASYNC251": ["import time\nasync def f():\n\ttime.sleep(1)"],
	"S110": ["try:\n\tf()\nexcept Exception:\n\tpass"],
	"DTZ003": ["import datetime\ndatetime.datetime.utcnow()"],
	"TID251": ["import shutil\nshutil.move(a, b)", "from dataclasses import dataclass"],
	"PTH118": ["import os\nos.path.join(a, b)"],
	"RET505": ["def f(a):\n\tif a:\n\t\treturn 1\n\telse:\n\t\treturn 2"],
}
PY_CLEAN = """from contextlib import closing, suppress
from datetime import UTC, datetime
from pathlib import Path
import asyncio, itertools, sqlite3, sys

# A comment with a: colon.
async def f(xs, done=None):
	async with asyncio.TaskGroup() as tg:
		tasks = [tg.create_task(asyncio.sleep(x, x)) for x in xs]
	return [t.result() for t in tasks]


def f2():
	return f"{", ".join(sys.argv[1:])} {datetime.now(UTC)} {[*itertools.batched(sys.argv, 2)]}"


with closing(sqlite3.connect("x")) as c, c:
	c.execute("select ?", (1,))
with suppress(FileNotFoundError):
	Path("a").write_text(f2(), encoding="utf-8")
asyncio.run(f([1]))
"""


def python(text, *args, name="a.py"):
	code, out, _ = scan({name: text}, "{}", *args, script=PYTHON)
	return code, out.replace("\r\n", "\n")


def python_case(rule, text):
	def check():
		code, out = python(text)
		assert code == 1 and f": {rule}: " in out, out

	return check


CASES += [(f"python {rule} {i}", python_case(rule, text)) for rule, texts in PY_HIT.items() for i, text in enumerate(texts, 1)]


@case
def python_house_style_is_clean():
	same(python(PY_CLEAN), (0, "1 files checked: 0 found\n"))


@case
def python_calls_that_only_look_unawaited_are_clean():
	same(python("import asyncio\nasync def f(): ...\ndef g(): ...\nasync def h():\n\tawait f()\n\tg()\nasyncio.run(f())")[0], 0)
	same(python("class A:\n\tasync def go(self): ...\nclass B:\n\tdef run(self):\n\t\tself.go()\ndef go(): ...\ngo()")[0], 0)


@case
def python_guarded_processes_are_clean():
	pool = "from concurrent.futures import ProcessPoolExecutor\ndef g():\n\treturn ProcessPoolExecutor()\n"
	rest = ['if __name__ == "__main__":\n\tg()\n', "print(1)\n", "import multiprocessing, psutil\nprint(multiprocessing.cpu_count(), psutil.Process())\n", "from multiprocessing.dummy import Pool\nwith Pool() as p:\n\tprint(p)\n", "class A:\n\tdef run(self):\n\t\treturn ProcessPoolExecutor()\ndef run(): ...\nrun()\n"]
	same([python(pool + x)[0] for x in rest], [0] * 5)


@case
def python_a_decorated_coroutine_may_run_itself():
	same(python("from cli import run\n@run\nasync def main(): ...\nmain()\nclass A:\n\t@run\n\tasync def f(self): ...\n\tdef g(self):\n\t\tself.f()")[0], 0)


@case
def python_windowed_scripts_are_checked():
	assert "a.pyw:1: B006" in python("def f(a=[]): ...", name="a.pyw")[1]


@case
def python_notebooks_are_checked_by_cell():
	cells = [{"cell_type": "markdown", "metadata": {}, "source": ["# x"]}] + [{"cell_type": "code", "metadata": {}, "outputs": [], "execution_count": None, "source": x} for x in (["%time 1\n", "def f(a: int):\n", "\treturn a"], ["def g(a=[]): ..."])]
	code, out = python(json.dumps({"cells": cells, "metadata": {}, "nbformat": 4, "nbformat_minor": 5}), name="a.ipynb")
	assert code == 1 and "cell 2:2: annotation" in out and "cell 3:1: B006" in out, out


@case
def python_reports_a_file_it_cannot_read_and_goes_on():
	code, out, _ = scan({"a.py": "def f(a=[]): ...", "b.ipynb": "", "c.ipynb": "{}", "d.py": "# -*- coding: cp1252 -*-\nx = '\u00e9'".encode("cp1252")}, "{}", script=PYTHON)
	assert code == 1 and "a.py:1: B006" in out and "b.ipynb:1: unreadable" in out and "c.ipynb:1: unreadable" in out and "d.py:1: E902" in out, out


@case
def python_notebooks_need_no_process_guard():
	cell = {"cell_type": "code", "metadata": {}, "outputs": [], "execution_count": None, "source": "from concurrent.futures import ProcessPoolExecutor\nwith ProcessPoolExecutor() as p:\n\tprint(p)"}
	same(python(json.dumps({"cells": [cell], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}), name="a.ipynb")[0], 0)


@case
def python_encoding_is_left_out_from_3_15():
	text = "from pathlib import Path\nprint(Path('a').read_text())"
	same([python(text, "--target", v)[0] for v in ("3.14", "3.15")], [1, 0])


@case
def python_with_warnings_as_errors_still_reads_the_file():
	_, out, _ = scan({"a.py": 'def f(a: int):\n\treturn "\\d"'}, "{}", script=PYTHON, env={"PYTHONWARNINGS": "error"})
	assert ": annotation: " in out, out


@case
def python_ignores_the_settings_of_the_project():
	same(scan({"a.py": "def f(a=[]): ...", "ruff.toml": 'exclude = ["*.py"]'}, "{}", script=PYTHON)[0], 1)


@case
def python_target_decides_which_syntax_exists():
	text = "try:\n\tint('a')\nexcept ValueError, TypeError:\n\tprint(1)\n"
	code, out = python(text)
	assert code == 1 and "invalid-syntax" in out, out
	code, out = python(text, "--target", "3.14")
	assert code == 0 and ("ruff only" in out) == (sys.version_info < (3, 14)), out


@case
def python_nothing_checked_exits_2():
	same(scan({"a.txt": "x"}, "{}", script=PYTHON)[0], 2)
	same(scan({"a.py": "x = 1"}, "{}/nowhere", script=PYTHON)[0], 2)
	same(scan({"a.py": "x = 1"}, "{}", "--target", "latest", script=PYTHON)[0], 2)


def verdict(fn):
	try:
		fn()
		return ""
	except Exception as e:  # noqa: BLE001 - a case fails on any error
		return f"{type(e).__name__}: {str(e)[:600]}"


def table_case(rule, file, text, expected):
	def check():
		assert (rule in [x[0] for x in found({file: text})]) == expected, f"{'missed' if expected else 'flagged'}: {text!r}"

	return check


CASES += [(f"{kind} {rule} {i}", table_case(rule, file, text, table is HIT)) for table, kind in ((HIT, "hit"), (MISS, "miss")) for rule, texts in table.items() for i, (file, text) in enumerate(texts, 1)]
chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
	results = list(zip(chosen, pool.map(lambda c: verdict(c[1]), chosen), strict=True))
failed = [f"{name}: {why}" for (name, _), why in results if why]
print(*(f"FAIL {line}" for line in failed), f"{len(chosen) - len(failed)} of {len(chosen)} passed", sep="\n")
raise SystemExit(bool(failed) or not chosen)

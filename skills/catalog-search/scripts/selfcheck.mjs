// The check bar of fetch-resumable.mjs and cups.mjs: `bun selfcheck.mjs [name part]`. Needs no network.
// Both scripts run whole. A preload gives them made-up pages, worded like the real ones, and a clock that only counts.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const HERE = import.meta.dir;
const ROOT = fs.mkdtempSync(path.join(os.tmpdir(), "cups check é "));
const PRELOAD = path.join(ROOT, "preload.mjs");
fs.writeFileSync(
	PRELOAD,
	`import fs from "node:fs";
const world = JSON.parse(fs.readFileSync(process.env.WORLD, "utf8")), log = (x) => fs.appendFileSync(process.env.LOG, JSON.stringify(x) + "\\n");
const real = setTimeout, now = Date.now.bind(Date);
let ahead = 0;
Date.now = () => now() + ahead;
globalThis.setTimeout = (fn, ms, ...rest) => { log({ sleep: ms }); ahead += ms; return real(fn, 0, ...rest); };
const asked = {};
globalThis.fetch = async (url) => {
	const answers = world[url] ?? world["*"] ?? [{ status: 404 }];
	const a = answers[Math.min(asked[url] = (asked[url] ?? -1) + 1, answers.length - 1)];
	log({ url, ahead });
	if (a.error) throw new Error(a.error);
	const r = new Response(a.html ?? "", { status: a.status ?? 200, headers: a.headers });
	Object.defineProperty(r, "url", { value: a.page ?? url });
	return r;
};
`,
);

const CASES = [];
const test = (name, fn) => CASES.push([name, fn]);
const same = (got, want, what = "") => {
	const [g, w] = [got, want].map((v) => JSON.stringify(v));
	if (g !== w) throw new Error(`${what} got ${g}, want ${w}`);
};
let count = 0;
const folder = () => {
	const dir = path.join(ROOT, `${++count} run`);
	fs.mkdirSync(dir);
	return dir;
};
const run = (script, args, env = {}) => {
	const r = Bun.spawnSync([
		process.execPath,
		...(env.WORLD ? ["--preload", PRELOAD] : []),
		path.join(HERE, script),
		...args,
	], {
		env: { ...process.env, CONC: "", DELAY: "", LIMIT: "", ...env },
	});
	return { code: r.exitCode, out: r.stdout.toString(), err: r.stderr.toString() };
};
const FO = (slug) => `https://www.freeones.com/${slug}/bio/`, BP = (slug) => `https://www.babepedia.com/babe/${slug}`;
const freeones = (name, body) => ({
	html: `<html><head><title>${name} bio | Read the full profile at FreeOnes</title>
<script>var x = {"a":"Boobs natural","b":"Cup ZZ"}</script></head><body><h1>${name}</h1>${body}<p>Watch Big Boobs Natural 4</p></body></html>`,
});
const babepedia = (name, body) => ({
	html:
		`<title>${name} - Free pics, galleries &amp; more at Babepedia</title><ul>${body}</ul><p>Big Boobs: Fake or not</p>`,
});
/** Runs the fetcher in `dir` against `world`; `names` is the roster. */
function fetchAll(site, names, world, { dir = folder(), env = {} } = {}) {
	const files = {
		roster: path.join(dir, "roster.json"),
		world: path.join(dir, "world.json"),
		log: path.join(dir, "log.txt"),
	};
	fs.writeFileSync(files.roster, JSON.stringify(names.map((name) => ({ name }))));
	fs.writeFileSync(files.world, JSON.stringify(world));
	fs.writeFileSync(files.log, "");
	const out = path.join(dir, "deep", "out");
	const r = run("fetch-resumable.mjs", [site, files.roster, out], { WORLD: files.world, LOG: files.log, ...env });
	const file = path.join(out, `${site}.json`);
	const log = fs.readFileSync(files.log, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l));
	return {
		...r,
		dir,
		out,
		file,
		rows: fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8")) : null,
		asked: log.filter((l) => l.url).map((l) => l.url),
		sleeps: log.filter((l) => "sleep" in l).map((l) => l.sleep),
		summary: r.out.trim() ? JSON.parse(r.out) : null,
	};
}

test("freeones: the url form and the fields", () => {
	const world = {
		[FO("aj-applegate")]: [freeones(
			"AJ Applegate",
			"<li>Boobs <a>fake</a></li><li>Bra <b>34C</b></li><li>Cup <a>C</a></li><li>Bust <a>86 cm</a></li><li>Bust<a>34 in</a></li><li>Height <a>157 cm</a></li>",
		)],
		[FO("zoe-oneil-st-clair")]: [
			freeones("Zoé O'Neil St-Clair", "<li>Boobs natural</li><li>Cup N/A</li><li>Bra N/A</li>"),
		],
	};
	const r = fetchAll("freeones", ["A.J. Applegate", "Zoé  O'Neil St-Clair", "No Body"], world);
	same(r.code, 0);
	const [a, z, n] = r.rows;
	same([a.boobs, a.cup, a.bra, a.bustCm, a.heightCm, a.found], ["fake", "C", "34C", "86", "157", true]);
	same([z.boobs, z.cup, z.bra], ["natural", null, null], "N/A is no size:");
	same([n.ok, n.found, n.boobs, n.url], [true, false, null, FO("no-body")]);
	same([r.summary.roster, r.summary.answered, r.summary.missing, r.summary.found, r.summary.withFlag], [
		3,
		3,
		0,
		2,
		2,
	]);
});

test("freeones: a script or a video title is no flag", () => {
	const r = fetchAll("freeones", ["Ann Lee"], { [FO("ann-lee")]: [freeones("Ann Lee", "<li>Height 160 cm</li>")] });
	same([r.rows[0].boobs, r.rows[0].cup, r.rows[0].heightCm], [null, null, "160"]);
});

test("babepedia: the url form, an alias, a note and the search page", () => {
	const world = {
		[BP("A.J._Applegate")]: [{
			...babepedia(
				"AJ Applegate",
				"<li>Bra/cup size:&nbsp;34C <a>show conversions</a></li><li>Boobs: <a>Fake/Enhanced</a></li>",
			),
			page: BP("AJ_Applegate"),
		}],
		[BP("Lisa_Ann")]: [
			babepedia("Lisa Ann", "<li>Bra/cup size: 36DDD show</li><li>Boobs: <a>Real</a> (Removed implants)</li>"),
		],
		[BP("De_Lite")]: [babepedia("De Lite", "<li>Bra/cup size: B</li><li>Boobs: Real/Natural</li>")],
		[BP("No_Body")]: [{
			html: "<title>Babepedia - Search results for 'No Body'</title><li>Boobs: Real</li>",
			page: "https://www.babepedia.com/search/No%20Body",
		}],
	};
	const r = fetchAll("babepedia", ["A.J. Applegate", "Lisa Ann", "de Lite", "No Body"], world);
	same(r.code, 0);
	same(r.rows.map((x) => [x.found, x.boobs, x.boobsNote ?? null, x.bra]), [
		[true, "fake", null, "34C"],
		[true, "real", "Removed implants", "36DDD"],
		[true, "real", null, "B"],
		[false, null, null, null],
	]);
	same(r.rows[0].page, BP("AJ_Applegate"));
});

test("a wall that answers 200 is a failure, not an empty bio", () => {
	const wall = { html: "<title>Just a moment...</title>" };
	for (const site of ["freeones", "babepedia"]) {
		const r = fetchAll(site, ["Ann Lee"], { "*": [wall] });
		same([r.code, r.rows, r.summary.missing], [1, [], 1], site);
		if (!r.summary.failed["Ann Lee"].includes("Just a moment")) throw new Error(JSON.stringify(r.summary));
	}
});

test("three failures in a row stop the run", () => {
	const r = fetchAll("freeones", ["A A", "B B", "C C", "D D", "E E"], { "*": [{ status: 403 }] });
	same([r.code, r.asked.length, r.summary.missing], [1, 3, 5]);
	if (!r.err.includes("stopped")) throw new Error(r.err);
});

test("waits grow after a status and after a network error, and Retry-After counts", () => {
	const page = freeones("Ann Lee", "<li>Boobs natural</li>");
	for (const bad of [{ status: 429 }, { error: "connection reset" }]) {
		const r = fetchAll("freeones", ["Ann Lee"], { "*": [bad, bad, bad, page] }, { env: { DELAY: "7" } });
		same([r.code, r.rows[0].boobs], [0, "natural"]);
		const waits = r.sleeps.filter((ms) => ms !== 7).map((ms) => Math.round(ms / 1000));
		same(waits, [3, 6, 12]);
	}
	const r = fetchAll("freeones", ["Ann Lee"], { "*": [{ status: 429, headers: { "retry-after": "50" } }, page] });
	same(r.sleeps.map((ms) => Math.round(ms / 1000)), [50, 2]);
});

test("it gives up on one name after ten tries", () => {
	const r = fetchAll("freeones", ["Ann Lee"], { "*": [{ status: 503 }] });
	same([r.code, r.asked.length, r.summary.failed], [1, 10, { "Ann Lee": "503" }]);
});

test("one page at a time, 1.5 s apart, by default", () => {
	const r = fetchAll("freeones", ["A A", "B B"], {
		[FO("a-a")]: [freeones("A A", "")],
		[FO("b-b")]: [freeones("B B", "")],
	});
	same(r.sleeps, [1500, 1500]);
});

test("a second run fetches only what is missing, and keeps the rest of the file", () => {
	const world = { "*": [freeones("Any", "<li>Boobs natural</li>")] };
	const one = fetchAll("freeones", ["A A", "B B"], world);
	const old = [
		{ name: "Old Url", url: "https://www.freeones.com/Old_Url/bio", ok: true, found: false, boobs: null },
		{ name: "Off Roster", url: "x", ok: true, found: true, boobs: "fake" },
	];
	fs.writeFileSync(one.file, `\uFEFF${JSON.stringify([...one.rows, ...old])}`);
	const two = fetchAll("freeones", ["A A", "B B", "Old Url", "C C"], world, { dir: one.dir });
	same(two.asked, [FO("old-url"), FO("c-c")]);
	same(two.rows.map((r) => [r.name, r.boobs]), [["A A", "natural"], ["B B", "natural"], ["Old Url", "natural"], [
		"Off Roster",
		"fake",
	], ["C C", "natural"]]);
	same([two.summary.answered, two.summary.missing], [4, 0], "only the roster counts:");
	const three = fetchAll("freeones", ["A A", "B B"], world, { dir: one.dir });
	same([three.code, three.asked], [0, []]);
	if (fs.readdirSync(one.out).join() !== "freeones.json") throw new Error(fs.readdirSync(one.out).join());
});

test("LIMIT, and a count of what is left", () => {
	const r = fetchAll("freeones", ["A A", "B B", "C C"], { "*": [freeones("Any", "")] }, { env: { LIMIT: "2" } });
	same([r.code, r.rows.length, r.summary.missing], [0, 2, 1]);
});

test("ten names without one page point at the url form", () => {
	const names = [..."ABCDEFGHIJ"].map((c) => `${c} X`);
	const r = fetchAll("freeones", names, {});
	same([r.code, r.summary.found], [1, 0]);
	if (!r.err.includes("url form")) throw new Error(r.err);
});

test("a wrong call or roster says so and writes nothing", () => {
	const dir = folder();
	const file = (name, text) => (fs.writeFileSync(path.join(dir, name), text), path.join(dir, name));
	const good = file("good.json", "[{\"name\":\"A A\"}]");
	const out = path.join(dir, "out");
	for (const args of [[], ["iafd", good, out], ["freeones", good]]) same(run("fetch-resumable.mjs", args).code, 2);
	for (const text of ["[]", "{}", "[{\"nome\":\"A\"}]", "[{\"name\":\"A\"},{\"name\":\" \"}]"]) {
		const bad = file("bad.json", text);
		for (const [script, args] of [["fetch-resumable.mjs", ["freeones", bad, out]], ["cups.mjs", [bad, out]]]) {
			const r = run(script, args);
			same([r.code, r.err.includes("bad.json")], [2, true], `${script} ${text}`);
		}
	}
	same(run("cups.mjs", [good]).code, 2);
	same(run("cups.mjs", [good, dir]).code, 2, "no site files:");
	same(fs.existsSync(out), false);
});

/** Runs cups.mjs over rows given as { name: [freeones fields, babepedia fields] }; null is no page. */
function cross(world, { roster = Object.keys(world), drop = {} } = {}) {
	const dir = folder();
	fs.writeFileSync(path.join(dir, "roster.json"), JSON.stringify(roster.map((name) => ({ name }))));
	for (const [i, site] of ["freeones", "babepedia"].entries()) {
		const rows = Object.entries(world).filter(([name]) => drop[site] !== name)
			.map(([name, sides]) => ({
				name,
				url: "u",
				page: `https://${site}/${name}`,
				ok: true,
				found: Boolean(sides[i]),
				...sides[i],
			}));
		fs.writeFileSync(path.join(dir, `${site}.json`), JSON.stringify(rows));
	}
	const r = run("cups.mjs", [path.join(dir, "roster.json"), dir]);
	const read = (f) => (fs.existsSync(path.join(dir, f)) ? fs.readFileSync(path.join(dir, f), "utf8") : "");
	const [head, ...lines] = read("cups.csv").trimEnd().split("\n").map((l) => l.split(","));
	return {
		...r,
		dir,
		csv: read("cups.csv"),
		report: read("cups-report.md"),
		rows: lines.map((l) => Object.fromEntries(l.map((v, i) => [head[i], v]))),
	};
}
const section = (report, title) =>
	report.split(`## ${title}`)[1].split("\n## ")[0].split("\n").slice(1).filter(Boolean);

test("cups: agree, single, conflict, unknown and noted", () => {
	const r = cross({
		Agree: [{ boobs: "natural", cup: "D" }, { boobs: "real", bra: "34D" }],
		Single: [{ boobs: "fake", cup: null }, null],
		Conflict: [{ boobs: "fake", cup: "D" }, { boobs: "real", bra: "34DD" }],
		Unknown: [null, null],
		Noted: [{ boobs: "fake", cup: "D" }, { boobs: "real", boobsNote: "Removed implants", bra: "36D" }],
		NotedOnly: [null, { boobs: "fake", boobsNote: "x", bra: null }],
		Enhanced: [null, { boobs: "enhanced", bra: null }],
	});
	same(r.code, 0);
	same(r.rows.map((x) => [x.name, x.cup_status, x.final_cup, x.boobs_status, x.final_boobs]), [
		["Agree", "agree", "D", "agree", "natural"],
		["Single", "unknown", "", "single", "fake"],
		["Conflict", "conflict", "", "conflict", ""],
		["Unknown", "unknown", "", "unknown", ""],
		["Noted", "agree", "D", "noted", ""],
		["NotedOnly", "unknown", "", "noted", ""],
		["Enhanced", "unknown", "", "single", "fake"],
	]);
	same(section(r.report, "Conflicts"), ["- Conflict: cup D/DD, flag fake/natural"]);
	same(section(r.report, "Flag with a note").length, 2);
	same(section(r.report, "Unknown on both"), ["- Unknown"]);
	same(section(r.report, "Not fetched"), ["none"]);
});

test("cups: every letter of a cup counts on both sites, and a word is no cup", () => {
	const r = cross({
		Triple: [{ cup: "DDD" }, { bra: "38DDD" }],
		Four: [{ cup: "DDDD" }, { bra: "38DDDD" }],
		Bare: [{ cup: "N" }, { bra: "n" }],
		Word: [{ cup: null }, { bra: "Boobs" }],
		Band: [{ cup: null }, { bra: "34" }],
	});
	same(r.rows.map((x) => [x.cup_status, x.final_cup]), [["agree", "DDD"], ["agree", "DDDD"], ["agree", "N"], [
		"unknown",
		"",
	], ["unknown", ""]]);
});

test("cups: rows that are missing or from the old script are named, and exit 1", () => {
	const r = cross({ A: [{ boobs: "fake" }, { boobs: "fake" }], B: [null, null] }, { drop: { babepedia: "A" } });
	same([r.code, section(r.report, "Not fetched")], [1, ["- babepedia: A"]]);
	const file = path.join(r.dir, "freeones.json");
	const rows = JSON.parse(fs.readFileSync(file, "utf8"));
	delete rows[1].page;
	fs.writeFileSync(file, JSON.stringify(rows));
	same(run("cups.mjs", [path.join(r.dir, "roster.json"), r.dir]).code, 1);
	same(section(fs.readFileSync(path.join(r.dir, "cups-report.md"), "utf8"), "Not fetched"), [
		"- freeones: B",
		"- babepedia: A",
	]);
	fs.writeFileSync(file, "[{\"title\":\"x\"}]");
	same(run("cups.mjs", [path.join(r.dir, "roster.json"), r.dir]).code, 2, "another shape:");
});

test("cups: repeated and quoted names", () => {
	const r = cross({ "Ann \"X\", Lee": [{ boobs: "fake" }, null] }, {
		roster: ["Ann \"X\", Lee", " Ann \"X\", Lee "],
	});
	same(r.csv.split("\n")[1].startsWith("\"Ann \"\"X\"\", Lee\","), true, r.csv);
	same([r.csv.trimEnd().split("\n").length, r.report.includes("Roster 2 rows, 1 names (repeated: Ann \"X\", Lee)")], [
		2,
		true,
	]);
});

test("the two scripts agree on a row's shape", () => {
	const dir = folder();
	const f = fetchAll(
		"freeones",
		["Ann Lee"],
		{ "*": [freeones("Ann Lee", "<li>Boobs natural</li><li>Cup C</li>")] },
		{ dir },
	);
	fetchAll("babepedia", ["Ann Lee"], {
		"*": [babepedia("Ann Lee", "<li>Bra/cup size: 34C x</li><li>Boobs: Real</li>")],
	}, { dir });
	const r = run("cups.mjs", [path.join(dir, "roster.json"), f.out]);
	same(r.code, 0, r.err);
	same(
		fs.readFileSync(path.join(f.out, "cups.csv"), "utf8").split("\n")[1].startsWith(
			"Ann Lee,C,agree,C,C,natural,agree,",
		),
		true,
	);
});

const wanted = process.argv[2]?.toLowerCase() ?? "";
const chosen = CASES.filter(([name]) => name.toLowerCase().includes(wanted));
let bad = 0;
for (const [name, fn] of chosen) {
	try {
		fn();
		console.log(`ok    ${name}`);
	} catch (e) {
		bad++;
		console.log(`FAIL  ${name}\n      ${e.message}`);
	}
}
fs.rmSync(ROOT, { recursive: true, force: true, maxRetries: 5 });
console.log(`${chosen.length - bad} of ${chosen.length} passed`);
process.exitCode = bad || !chosen.length ? 1 : 0;

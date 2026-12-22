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
	if (a.crash) process.exit(9);
	if (a.error) throw new Error(a.error);
	const r = new Response(a.html ?? "", { status: a.status ?? 200, headers: a.headers });
	Object.defineProperty(r, "url", { value: a.page ?? url });
	return r;
};
`,
);

// Every run gets the preload, so that a guard that breaks can never reach the real sites.
const NOWHERE = path.join(ROOT, "nowhere.json");
fs.writeFileSync(NOWHERE, "{}");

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
		"--preload",
		PRELOAD,
		path.join(HERE, script),
		...args,
	], {
		env: { ...process.env, CONC: "", DELAY: "", LIMIT: "", WORLD: NOWHERE, LOG: `${NOWHERE}.log`, ...env },
	});
	return { code: r.exitCode, out: r.stdout.toString(), err: r.stderr.toString() };
};
const FO = (slug) => `https://www.freeones.com/${slug}/bio/`, BP = (slug) => `https://www.babepedia.com/babe/${slug}`;
/** A bio page in each site's markup. `rows` are [label, value HTML]; the rest is text that must not be read as one. */
const freeones = (name, ...rows) => ({
	html: `<html><head><title>${name} bio | Read the full profile at FreeOnes</title>
<script>var x = {"a":"Boobs natural","b":"<dt>Cup</dt><dd>ZZ</dd>"}</script></head><body><h1>${name}</h1><dl>${
		rows.map(([k, v]) => `<div><dt class="l"> ${k} </dt> <dd class="v">${v}</dd></div>`).join("\n")
	}</dl><p>Watch Boobs natural 4, Cup A</p></body></html>`,
});
const babepedia = (name, ...rows) => ({
	html: `<title>${name} - Free pics, galleries &amp; more at Babepedia</title>${
		rows.map(([k, v]) =>
			`<div class="info-item">\n<span class="label">${k}:</span> <span class="value">${v}</span>\n</div>`
		).join("\n")
	}<p>Big Boobs: Fake or not</p>`,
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
			["Boobs", "<a>fake</a>"],
			["Bra", "<b>34C</b>"],
			["Cup", "<a>DDDD</a>"],
			["Bust", "<a>86 cm</a>"],
			["Bust", "<a>34 in</a>"],
			["Height", "<a>157 cm</a>"],
		)],
		[FO("zoe-oneil-st-clair")]: [
			freeones("Zoé O'Neil St-Clair", ["Boobs", "natural"], ["Cup", "N/A"], ["Bra", "N/A"]),
		],
	};
	const r = fetchAll("freeones", ["A.J. Applegate", "Zoé  O'Neil St-Clair", "No Body"], world);
	same(r.code, 0);
	const [a, z, n] = r.rows;
	same([a.boobs, a.cup, a.bra, a.bustCm, a.heightCm, a.found], ["fake", "DDDD", "34C", "86", "157", true]);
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

test("a flag in words that are not known becomes a note, never nothing", () => {
	const cases = [
		["Fake/Enhanced (?)", "fake", "?"],
		["Fake/Real", null, "Fake/Real"],
		["Formerly Fake/Enhanced", null, "Formerly Fake/Enhanced"],
		["Natural", "natural", null],
		["natural (until 2015)", "natural", "until 2015"],
		["N/A", null, null],
		["Unknown", null, null],
	];
	for (const [site, page, at] of [["freeones", freeones, FO("ann-lee")], ["babepedia", babepedia, BP("Ann_Lee")]]) {
		for (const [text, boobs, note] of cases) {
			const r = fetchAll(site, ["Ann Lee"], { [at]: [page("Ann Lee", ["Boobs", `<a>${text}</a>`])] });
			same([r.rows[0].boobs, r.rows[0].boobsNote], [boobs, note], `${site} "${text}"`);
		}
	}
});

test("freeones: a script or a video title is no flag", () => {
	const r = fetchAll("freeones", ["Ann Lee"], { [FO("ann-lee")]: [freeones("Ann Lee", ["Height", "160 cm"])] });
	same([r.rows[0].boobs, r.rows[0].cup, r.rows[0].heightCm], [null, null, "160"]);
});

test("babepedia: the url form, an alias, a note and the search page", () => {
	const world = {
		[BP("A.J._Applegate")]: [{
			...babepedia(
				"AJ Applegate",
				["Bra/cup size", "34C <a>show conversions</a>"],
				["Boobs", "<a>Fake/Enhanced</a>"],
			),
			page: BP("AJ_Applegate"),
		}],
		[BP("Lisa_Ann")]: [
			babepedia("Lisa Ann", ["Bra/cup size", "36DDD show"], ["Boobs", "<a>Real</a> (Removed implants)"]),
		],
		[BP("De_Lite")]: [babepedia("De Lite", ["Bra/cup size", "B"], ["Boobs", "Real/Natural"])],
		[BP("Unsized")]: [babepedia("Unsized", ["Bra/cup size", "N/A"])],
		[BP("Was_Fake")]: [babepedia("Was Fake", ["Boobs", "<a>Fake/Enhanced</a> (Removed implants)"])],
		[BP("No_Brackets")]: [babepedia("No Brackets", ["Boobs", "<a>Fake/Enhanced</a> - removed 2019"])],
		[BP("No_Body")]: [{
			html:
				"<title>Babepedia - Search results for 'No Body'</title><span class=\"label\">Boobs:</span> <span class=\"value\">Real</span>",
			page: "https://www.babepedia.com/search/No%20Body",
		}],
	};
	const names = ["A.J. Applegate", "Lisa Ann", "de Lite", "No Body", "Unsized", "Was Fake", "No Brackets"];
	const r = fetchAll("babepedia", names, world);
	same(r.code, 0);
	same(r.rows.map((x) => [x.found, x.boobs, x.boobsNote ?? null, x.bra]), [
		[true, "fake", null, "34C"],
		[true, "real", "Removed implants", "36DDD"],
		[true, "real", null, "B"],
		[false, null, null, null],
		[true, null, null, null],
		[true, "fake", "Removed implants", null],
		[true, "fake", "removed 2019", null],
	]);
	same(r.rows[0].page, BP("AJ_Applegate"));
});

test("babepedia: the search page is known by its address or its title", () => {
	const real = "<span class=\"label\">Boobs:</span> <span class=\"value\">Real</span>";
	for (
		const answer of [
			{ html: `<title>Babepedia</title>${real}`, page: "https://www.babepedia.com/search/No%20Body" },
			{ html: `<title>Babepedia - Search results for 'No Body'</title>${real}` },
		]
	) {
		const r = fetchAll("babepedia", ["No Body"], { [BP("No_Body")]: [answer] });
		same([r.rows[0].ok, r.rows[0].found, r.rows[0].boobs], [true, false, null]);
	}
});

test("babepedia: other text is no flag", () => {
	const r = fetchAll("babepedia", ["Ann Lee"], { [BP("Ann_Lee")]: [babepedia("Ann Lee", ["Height", "160 cm"])] });
	same([r.code, r.rows[0].found, r.rows[0].boobs, r.rows[0].bra], [0, true, null, null]);
});

test("a wall or an empty page that answers 200 is a failure, not an empty bio", () => {
	for (const site of ["freeones", "babepedia"]) {
		for (const html of ["<title>Just a moment...</title>", ""]) {
			const r = fetchAll(site, ["Ann Lee"], { "*": [{ html }] });
			same([r.code, r.rows.map((x) => x.ok), r.summary.missing], [1, [false], 1], `${site} "${html}"`);
			same(r.summary.failed["Ann Lee"], `no bio page: "${html ? "Just a moment..." : ""}"`);
		}
	}
});

test("three failures in a row stop the run", () => {
	const r = fetchAll("freeones", ["A A", "B B", "C C", "D D", "E E"], { "*": [{ status: 403 }] });
	same([r.code, r.asked.length, r.summary.missing], [1, 3, 5]);
	if (!r.err.includes("stopped")) throw new Error(r.err);
});

test("waits grow after a status and after a network error, and Retry-After counts", () => {
	const page = freeones("Ann Lee", ["Boobs", "natural"]);
	for (const bad of [{ status: 429 }, { error: "connection reset" }]) {
		const r = fetchAll("freeones", ["Ann Lee"], { "*": [bad, bad, bad, page] }, { env: { DELAY: "7" } });
		same([r.code, r.rows[0].boobs], [0, "natural"]);
		const waits = r.sleeps.filter((ms) => ms !== 7).map((ms) => Math.round(ms / 1000));
		same(waits, [3, 6, 12]);
	}
	const r = fetchAll("freeones", ["Ann Lee"], { "*": [{ status: 429, headers: { "retry-after": "50" } }, page] });
	same(r.sleeps.map((ms) => Math.round(ms / 1000)), [50, 2]);
});

test("names that failed go last, so they cannot stop the rest", () => {
	const names = [..."ABCDEFGHIJKL"].map((c) => `${c} X`), bad = ["B X", "D X", "F X"];
	const world = Object.fromEntries(
		names.map((
			n,
		) => [FO(`${n[0].toLowerCase()}-x`), [bad.includes(n) ? { status: 403 } : freeones(n, ["Boobs", "fake"])]]),
	);
	const one = fetchAll("freeones", names, world, { env: { LIMIT: "7" } });
	same([one.code, one.summary.missing], [1, 8]);
	const two = fetchAll("freeones", names, world, { dir: one.dir });
	same([two.code, two.summary.missing, Object.keys(two.summary.failed)], [1, 3, bad]);
	const more = [...bad, "H X"],
		late = Object.fromEntries(more.map((n) => [FO(`${n[0].toLowerCase()}-x`), [{ status: 403 }]]));
	const three = fetchAll("freeones", more, late), four = fetchAll("freeones", more, late, { dir: three.dir });
	same([three.asked.length, four.asked], [3, ["h-x", "b-x", "d-x"].map(FO)], "the longest ago first:");
	const five = fetchAll("freeones", more, late, { dir: three.dir });
	same(five.asked[0], FO("f-x"));
});

test("it gives up on one name after ten tries", () => {
	const r = fetchAll("freeones", ["Ann Lee"], { "*": [{ status: 503 }] });
	same([r.code, r.asked.length, r.summary.failed], [1, 10, { "Ann Lee": "503" }]);
	same(Math.max(...r.sleeps), 120_000, "the longest wait:");
});

test("each status that passes is tried again, and any other is not", () => {
	const page = freeones("Ann Lee", ["Boobs", "natural"]);
	for (const status of [429, 500, 502, 503, 504]) {
		const r = fetchAll("freeones", ["Ann Lee"], { "*": [{ status }, page] });
		same([r.code, r.asked.length], [0, 2], String(status));
	}
	same(fetchAll("freeones", ["Ann Lee"], { "*": [{ status: 410 }, page] }).asked.length, 1);
});

test("no network, or a long wait that the site asks for, ends the run early", () => {
	const names = ["A A", "B B", "C C", "D D", "E E"];
	const off = fetchAll("freeones", names, { "*": [{ error: "no such host" }] });
	same([off.code, off.asked.length], [1, 12]);
	const wait = fetchAll("freeones", names, { "*": [{ status: 429, headers: { "retry-after": "3600" } }] });
	same([wait.code, wait.asked.length, wait.err.includes("60 min")], [1, 1, true]);
});

test("CONC pages at once, and never more", () => {
	const world = { "*": [freeones("Any")] }, dir = folder();
	const r = fetchAll("freeones", ["A A", "B B", "C C"], world, { dir, env: { CONC: "2" } });
	const steps = fs.readFileSync(path.join(dir, "log.txt"), "utf8").trim().split("\n").map((l) =>
		"url" in JSON.parse(l)
	);
	same([r.code, steps.slice(0, 3)], [0, [true, true, false]]);
});

test("one page at a time, 1.5 s apart, by default", () => {
	const r = fetchAll("freeones", ["A A", "B B"], {
		[FO("a-a")]: [freeones("A A")],
		[FO("b-b")]: [freeones("B B")],
	});
	same(r.sleeps, [1500, 1500]);
});

test("a second run fetches only what is missing, and keeps the rest of the file", () => {
	const world = { "*": [freeones("Any", ["Boobs", "natural"])] };
	const one = fetchAll("freeones", ["A A", "B B"], world);
	const old = [
		{
			name: "Old Url",
			url: "https://www.freeones.com/Old_Url/bio",
			page: "x",
			ok: true,
			found: false,
			boobs: null,
		},
		{ name: "No Page", url: FO("no-page"), ok: true, found: false, boobs: null },
		{ name: "Off Roster", url: "x", ok: true, found: true, boobs: "fake" },
	];
	fs.writeFileSync(one.file, `\uFEFF${JSON.stringify([...one.rows, ...old])}`);
	const two = fetchAll("freeones", ["A A", "B B", "Old Url", "No Page", "C C"], world, { dir: one.dir });
	same(two.asked, [FO("old-url"), FO("no-page"), FO("c-c")]);
	same(two.rows.map((r) => [r.name, r.boobs]), [["A A", "natural"], ["B B", "natural"], ["Old Url", "natural"], [
		"No Page",
		"natural",
	], [
		"Off Roster",
		"fake",
	], ["C C", "natural"]]);
	same([two.summary.answered, two.summary.missing], [5, 0], "only the roster counts:");
	const three = fetchAll("freeones", ["A A", "B B"], world, { dir: one.dir });
	same([three.code, three.asked], [0, []]);
	fs.utimesSync(one.file, 1000, 1000);
	fetchAll("freeones", ["A A", "B B"], world, { dir: one.dir });
	same(fs.statSync(one.file).mtimeMs, 1_000_000, "a run with nothing to fetch keeps the modified time:");
	if (fs.readdirSync(one.out).join() !== "freeones.json") throw new Error(fs.readdirSync(one.out).join());
});

test("rows are saved on the way, not only at the end", () => {
	const names = [..."ABCDEFGHIJKL"].map((c) => `${c} X`), world = { "*": [freeones("Any", ["Boobs", "fake"])] };
	const r = fetchAll("freeones", names, { ...world, [FO("l-x")]: [{ crash: true }] });
	same([r.code, r.rows.length], [9, 10]);
});

test("a site file in another shape is left alone", () => {
	for (const text of ["[{\"title\":\"x\"},{\"title\":\"y\"}]", "[null]"]) {
		const dir = folder(), file = path.join(dir, "deep", "out", "freeones.json");
		fs.mkdirSync(path.dirname(file), { recursive: true });
		fs.writeFileSync(file, text);
		const r = fetchAll("freeones", ["A A"], { "*": [freeones("Any")] }, { dir });
		same([r.code, r.asked.length, fs.readFileSync(file, "utf8")], [2, 0, text]);
	}
});

test("LIMIT, and a count of what is left", () => {
	const r = fetchAll("freeones", ["A A", "B B", "C C"], { "*": [freeones("Any")] }, { env: { LIMIT: "2" } });
	same([r.code, r.rows.length, r.summary.missing], [0, 2, 1]);
});

test("ten names with no page, or no value, point at a changed site, on every run", () => {
	const names = [..."ABCDEFGHIJ"].map((c) => `${c} X`);
	for (const [world, clue] of [[{}, "url form"], [{ "*": [freeones("Any")] }, "check parse"]]) {
		const one = fetchAll("freeones", names, world), two = fetchAll("freeones", names, world, { dir: one.dir });
		same([one.code, two.code, two.asked.length, one.err.includes(clue), two.err.includes(clue)], [
			1,
			1,
			0,
			true,
			true,
		], clue);
	}
});

test("few pages, or few flags, get a warning and still exit 0", () => {
	const names = [..."ABCDEFGHIJKL"].map((c) => `${c} X`), url = (n) => FO(`${n[0].toLowerCase()}-x`);
	const world = (page, count) => Object.fromEntries(names.slice(0, count).map((n) => [url(n), [page]]));
	const full = freeones("Any", ["Boobs", "fake"], ["Bra", "34C"]), noFlag = freeones("Any", ["Bra", "34C"]);
	for (
		const [pages, clue] of [
			[world(full, 5), "few names have a page"],
			[{ ...world(noFlag, 12), ...world(full, 5) }, "few names have a real-or-fake flag"],
			[world(noFlag, 6), "few names have a real-or-fake flag"],
			[world(full, 6), ""],
		]
	) {
		const r = fetchAll("freeones", names, pages);
		same(
			[r.code, r.summary.missing, r.err.includes("few names"), r.err.includes(clue)],
			[0, 0, clue !== "", true],
			clue,
		);
	}
});

test("a setting that is no whole number stops the run before the first page", () => {
	const wrong = [["CONC", "0"], ["CONC", "two"], ["DELAY", "1.5s"], ["DELAY", "-1"], ["LIMIT", "-1"], [
		"LIMIT",
		"2.5",
	]];
	for (const [key, value] of wrong) {
		const r = fetchAll("freeones", ["A A"], { "*": [freeones("Any")] }, { env: { [key]: value } });
		same([r.code, r.asked.length, r.err.includes(`${key}=${value}`)], [2, 0, true], `${key}=${value}`);
	}
	const r = fetchAll("freeones", ["A A"], { "*": [freeones("Any")] }, { env: { DELAY: "0" } });
	same([r.code, r.asked.length], [0, 1], "DELAY=0:");
});

test("a roster in another encoding than UTF-8 stops the run", () => {
	const dir = folder(), roster = path.join(dir, "ansi.json");
	fs.writeFileSync(roster, Buffer.from("[{\"name\":\"Zo\u00e9 Lee\"}]", "latin1"));
	for (const [script, args] of [["fetch-resumable.mjs", ["freeones", roster, dir]], ["cups.mjs", [roster, dir]]]) {
		const r = run(script, args);
		same([r.code, r.err.includes("ansi.json")], [2, true], script);
	}
});

test("a wrong call or roster says so and writes nothing", () => {
	const dir = folder();
	const file = (name, text) => (fs.writeFileSync(path.join(dir, name), text), path.join(dir, name));
	const good = file("good.json", "[{\"name\":\"A A\"}]");
	const out = path.join(dir, "out");
	for (const args of [[], ["iafd", good, out], ["freeones", good]]) same(run("fetch-resumable.mjs", args).code, 2);
	for (const text of ["[]", "{}", "[{", "null", "[{\"nome\":\"A\"}]", "[{\"name\":\"A\"},{\"name\":\" \"}]"]) {
		const bad = file("bad.json", text);
		for (const [script, args] of [["fetch-resumable.mjs", ["freeones", bad, out]], ["cups.mjs", [bad, out]]]) {
			const r = run(script, args);
			same([r.code, r.err.includes("bad.json")], [2, true], `${script} ${text}`);
		}
	}
	same(run("cups.mjs", [good]).code, 2);
	same(run("cups.mjs", [good, dir]).code, 2, "no site files:");
	for (const text of ["{}", "[{", "[null]"]) {
		file("freeones.json", text);
		file("babepedia.json", "[]");
		same(run("cups.mjs", [good, dir]).code, 2, `a site file with ${text}:`);
	}
	for (
		const [script, args] of [["fetch-resumable.mjs", ["freeones", `${dir}/none.json`, out]], ["cups.mjs", [
			`${dir}/none.json`,
			dir,
		]]]
	) {
		same(run(script, args).code, 2, `${script} with no roster file:`);
	}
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
				url: `https://${site}/${encodeURIComponent(name)}`,
				page: `https://${site}/${encodeURIComponent(name)}`,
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

test("cups: a page of another name is no proof, and other punctuation is the same name", () => {
	const r = cross({
		"Ann Lee": [{ boobs: "fake", cup: "D", page: "https://freeones/ann-leeds/bio/" }, null],
		"A.J. Apple": [
			{ boobs: "fake", url: "https://freeones/aj-apple/bio/", page: "https://freeones/aj-apple/bio" },
			{ boobs: "fake", url: "https://babepedia/babe/A.J._Apple", page: "https://babepedia/babe/AJ_Apple" },
		],
		"Zoé Lee": [{ boobs: "fake", url: "https://freeones/zoe-lee", page: "https://freeones/zo%C3%A9-lee" }, null],
		"Bea Lee": [null, { boobs: "fake", page: "https://babepedia/babe/Bea_Leeds" }],
	});
	same(r.rows.map((x) => [x.cup_status, x.final_cup, x.boobs_status, x.final_boobs]), [
		["moved", "", "moved", ""],
		["unknown", "", "agree", "fake"],
		["unknown", "", "single", "fake"],
		["moved", "", "moved", ""],
	]);
	same(section(r.report, "Landed on another name").length, 2);
});

test("cups: the report counts and lists the cup and the flag each on its own", () => {
	const r = cross({
		CupOnly: [{ boobs: "fake", cup: "D" }, { boobs: "fake", bra: "34E" }],
		FlagOnly: [{ boobs: "fake", cup: "D" }, { boobs: "real", bra: "34D" }],
		Same: [{ boobs: "fake", cup: "D" }, { boobs: "fake", bra: "34D" }],
		NoCup: [{ boobs: "fake" }, { boobs: "real" }],
	});
	same(section(r.report, "Conflicts").map((l) => l.split(":")[0]), ["- CupOnly", "- FlagOnly", "- NoCup"]);
	for (const line of ["Cup: conflict 1, agree 2, unknown 1", "Real or fake: agree 2, conflict 2"]) {
		if (!r.report.includes(`\n${line}\n`)) throw new Error(r.report);
	}
});

test("cups: a report that cannot be written is no missing row", () => {
	const r = cross({ A: [{ boobs: "fake" }, { boobs: "fake" }] });
	fs.rmSync(path.join(r.dir, "cups.csv"));
	fs.mkdirSync(path.join(r.dir, "cups.csv"));
	const again = run("cups.mjs", [path.join(r.dir, "roster.json"), r.dir]);
	same([again.code, again.err.includes("cups.csv")], [2, true]);
});

test("cups: a FreeOnes note holds the flag back too", () => {
	const r = cross({ A: [{ boobs: null, boobsNote: "until 2015" }, { boobs: "fake" }] });
	same([r.rows[0].boobs_status, r.rows[0].final_boobs, r.rows[0].freeones_note], ["noted", "", "until 2015"]);
});

test("cups: every letter of a cup counts on both sites, and a word is no cup", () => {
	const r = cross({
		Triple: [{ cup: "DDD" }, { bra: "38DDD" }],
		Four: [{ cup: "DDDD" }, { bra: "38DDDD" }],
		Bare: [{ cup: "N" }, { bra: "n" }],
		Word: [{ cup: null }, { bra: "None" }],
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
	same([r.rows[0].boobs_status, r.rows[0].final_boobs, r.rows[0].freeones_boobs], ["unfetched", "", "fake"]);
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
		{ "*": [freeones("Ann Lee", ["Boobs", "natural"], ["Cup", "C"])] },
		{ dir },
	);
	fetchAll("babepedia", ["Ann Lee"], {
		"*": [babepedia("Ann Lee", ["Bra/cup size", "34C x"], ["Boobs", "Real"])],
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

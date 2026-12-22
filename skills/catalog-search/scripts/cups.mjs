// Cross-checks <outdir>/freeones.json and babepedia.json (from fetch-resumable.mjs) for a roster.
//   bun cups.mjs <roster.json> <outdir>     writes cups.csv and cups-report.md there
// Status of a value: agree (both sites) | single (one site, and the other answered without it) | conflict (they differ) |
//   unknown (neither has it) | unfetched (a site has not answered for this name, so it could still disagree) |
//   moved (a site answered with a page of another name: an alias, or somebody else), and for the flag also
//   noted (a site puts a remark beside it, such as removed implants, or words it in a way that is not known).
//   Only agree and single carry a final value.
// Exit: 0 written, 1 written with rows missing (run fetch-resumable.mjs again first), 2 wrong call or input, or a file that could not be written.
import fs from "node:fs";
import path from "node:path";
import { isAnswer, isMoved, readRoster, readSite, stop } from "./shared.mjs";

const [ROSTER, OUT] = process.argv.slice(2);
if (!ROSTER || !OUT) stop("usage: bun cups.mjs <roster.json> <outdir>");
const names = readRoster(ROSTER), uniq = [...new Set(names)];

const load = (site) => {
	const file = path.join(OUT, `${site}.json`);
	if (!fs.existsSync(file)) stop(`${file} is missing: run fetch-resumable.mjs ${site} first`);
	const rows = readSite(file);
	console.log(`${site}.json: ${rows.length} rows, modified ${fs.statSync(file).mtime.toISOString()}`);
	return new Map(rows.filter(isAnswer).map((r) => [r.name, r]));
};
const freeones = load("freeones"), babepedia = load("babepedia");
const lacking = [["freeones", freeones], ["babepedia", babepedia]]
	.map(([site, rows]) => [site, uniq.filter((n) => !rows.has(n))]).filter(([, gone]) => gone.length);

// A band and a cup ("34DD"), or a bare cup. A cup is one letter, repeated or not; anything else is a word, not a size.
const cupOf = (size) => size?.toUpperCase().match(/^\d*(([A-Z])\2{0,3})$/)?.[1] ?? "";
const flagOf = (b) => ({ real: "natural", natural: "natural", fake: "fake", enhanced: "fake" })[b] ?? "";
const judge = (a, b) => {
	if (a && b) return a === b ? ["agree", a] : ["conflict", ""];
	return a || b ? ["single", a || b] : ["unknown", ""];
};
const rows = uniq.map((name) => {
	const f = freeones.get(name), b = babepedia.get(name);
	const cups = [cupOf(f?.cup), cupOf(b?.bra)], flags = [flagOf(f?.boobs), flagOf(b?.boobs)];
	const none = !(f && b) ? ["unfetched", ""] : isMoved(f) || isMoved(b) ? ["moved", ""] : null;
	const [cup_status, final_cup] = none ?? judge(...cups);
	const [boobs_status, final_boobs] = none ?? (f.boobsNote || b.boobsNote ? ["noted", ""] : judge(...flags));
	return {
		name,
		final_cup,
		cup_status,
		freeones_cup: cups[0],
		babepedia_cup: cups[1],
		final_boobs,
		boobs_status,
		freeones_boobs: flags[0],
		babepedia_boobs: flags[1],
		freeones_note: f?.boobsNote ?? "",
		babepedia_note: b?.boobsNote ?? "",
		freeones_bra: f?.bra ?? "",
		babepedia_bra: b?.bra ?? "",
		freeones_url: f?.page ?? "",
		babepedia_url: b?.page ?? "",
	};
});

const cell = (v) => (/[",\r\n]/.test(v) ? `"${v.replaceAll("\"", "\"\"")}"` : v);
const csv = [Object.keys(rows[0]), ...rows.map(Object.values)].map((r) => r.map(cell).join(",")).join("\n");
/** Excel locks a file that it has open. That must not pass for exit 1, which says that rows are missing. */
const write = (name, text) => {
	try {
		fs.writeFileSync(path.join(OUT, name), text);
	} catch (e) {
		stop(`${name} was not written, so close it if it is open: ${e.message}`);
	}
};
write("cups.csv", `${csv}\n`);

const tally = (key) =>
	Object.entries(Object.groupBy(rows, (r) => r[key])).map(([k, v]) => `${k} ${v.length}`).join(", ");
const list = (some, line) => some.map((r) => `- ${line(r)}`).join("\n") || "none";
const pair = (a, b) => `${a || "-"}/${b || "-"}`;
const both = (r) =>
	`${r.name}: cup ${pair(r.freeones_cup, r.babepedia_cup)}, flag ${pair(r.freeones_boobs, r.babepedia_boobs)}`;
const repeats = [...new Set(names.filter((n, i) => names.indexOf(n) !== i))].join(", ") || "none";
const summary = `# Cups report

Roster ${names.length} rows, ${uniq.length} names (repeated: ${repeats}).
Cup: ${tally("cup_status")}
Real or fake: ${tally("boobs_status")}
Not fetched: ${lacking.map(([site, gone]) => `${site} ${gone.length}`).join(", ") || "none"}

Limits: neither site dates its flag, so a change over time shows only where one notes it. Band size is not compared. The sites often differ by one cup letter, so the cup is approximate and the flag is the stronger signal.
`;
const report = `${summary}
## Conflicts (FreeOnes/Babepedia)

${list(rows.filter((r) => [r.cup_status, r.boobs_status].includes("conflict")), both)}

## Flag with a note

${
	list(rows.filter((r) => r.boobs_status === "noted"), (r) =>
		`${both(r)}, note ${pair(r.freeones_note, r.babepedia_note)}`)
}

## Landed on another name

${
	list(rows.filter((r) => r.boobs_status === "moved"), (r) =>
		`${both(r)}, note ${pair(r.freeones_note, r.babepedia_note)}, ${pair(r.freeones_url, r.babepedia_url)}`)
}

## Unknown on both sites (cup and flag)

${list(rows.filter((r) => r.cup_status === "unknown" && r.boobs_status === "unknown"), (r) => r.name)}

## Not fetched

${lacking.map(([site, gone]) => `- ${site}: ${gone.join(", ")}`).join("\n") || "none"}
`;
write("cups-report.md", report);
console.log(summary);
if (lacking.length) {
	console.log("Rows are missing: run fetch-resumable.mjs again before you trust the report.");
	process.exitCode = 1;
}

// bun cups.mjs <roster.json> <outdir>   reads <outdir>/freeones.json + babepedia.json, writes cups.csv + cups-report.md
// Status per field: agree (two sources match) | single (one source) | conflict (sources differ, no final value) | unknown (neither).
import fs from "node:fs";
import path from "node:path";
const [ROSTER, OUT] = process.argv.slice(2);
const names = JSON.parse(fs.readFileSync(ROSTER, "utf8")).map((p) => p.name);
const uniq = [...new Set(names)];
const load = (f) => {
	const p = path.join(OUT, f), rows = JSON.parse(fs.readFileSync(p, "utf8"));
	if (rows.some((r) => !("name" in r) || !("ok" in r))) throw new Error(`${f}: rows lack name/ok keys`);
	console.log(`${f}: ${rows.length} rows, modified ${fs.statSync(p).mtime.toISOString()}`);
	return new Map(rows.map((r) => [r.name, r]));
};
const fo = load("freeones.json"), bp = load("babepedia.json");
const lackFo = uniq.filter((n) => !fo.has(n)), lackBp = uniq.filter((n) => !bp.has(n));
if (lackFo.length || lackBp.length) {
	console.log(
		`WARN missing rows: freeones ${lackFo.length}, babepedia ${lackBp.length}; run fetch-resumable.mjs again before trusting the report`,
	);
}
const boobsOf = (b) => (b === "real" || b === "natural" ? "natural" : b === "fake" || b === "enhanced" ? "fake" : "");
const cupOf = (s) => s?.match(/([A-Z]{1,2})$/)?.[1] ?? "";
const judge = (
	a,
	b,
) => (a && b ? (a === b ? ["agree", a] : ["conflict", ""]) : a || b ? ["single", a || b] : ["unknown", ""]);
const rows = uniq.map((name) => {
	const f = fo.get(name), b = bp.get(name);
	const fc = /^[A-Z]{1,3}$/.test(f?.cup ?? "") && f.cup !== "N" ? f.cup : "",
		bc = cupOf(b?.bra),
		fb = boobsOf(f?.boobs),
		bb = boobsOf(b?.boobs);
	const [cs, cv] = judge(fc, bc), [bs, bv] = judge(fb, bb);
	return {
		name,
		final_cup: cv,
		cup_status: cs,
		freeones_cup: fc,
		babepedia_cup: bc,
		final_boobs: bv,
		boobs_status: bs,
		freeones_boobs: fb,
		babepedia_boobs: bb,
		freeones_bra: f?.bra ?? "",
		babepedia_bra: b?.bra ?? "",
		freeones_url: f?.url ?? "",
		babepedia_url: b?.url ?? "",
	};
});
const cols = Object.keys(rows[0]), q = (v) => (/[",\n]/.test(v) ? `"${v.replace(/"/g, "\"\"")}"` : v);
fs.writeFileSync(
	path.join(OUT, "cups.csv"),
	[cols.join(","), ...rows.map((r) => cols.map((c) => q(String(r[c]))).join(","))].join("\n"),
);
const tally = (k) => JSON.stringify(Object.groupBy(rows, (r) => r[k]), (key, v) => (Array.isArray(v) ? v.length : v));
const dups = names.filter((n, i) => names.indexOf(n) !== i);
const list = (rs, fn) => rs.map(fn).join("\n") || "none";
const report = `# Cups report\n\nRoster ${names.length} rows, ${uniq.length} unique names (duplicates: ${
	[...new Set(dups)].join(", ") || "none"
}).\nCup: ${tally("cup_status")}\nBoobs: ${
	tally("boobs_status")
}\nLimit: neither site dates a flag; a later implant or removal is invisible. Band size is not compared. Sites often differ by one cup letter (D/DD), so treat cup as approximate and the real/fake flag as the stronger signal.\n\n## Conflicts\n${
	list(
		rows.filter((r) => r.cup_status === "conflict" || r.boobs_status === "conflict"),
		(r) =>
			`- ${r.name}: cup ${r.freeones_cup || "-"}/${r.babepedia_cup || "-"}, boobs ${r.freeones_boobs || "-"}/${
				r.babepedia_boobs || "-"
			}`,
	)
}\n\n## Unknown in both (cup and boobs)\n${
	list(rows.filter((r) => r.cup_status === "unknown" && r.boobs_status === "unknown"), (r) => `- ${r.name}`)
}\n`;
fs.writeFileSync(path.join(OUT, "cups-report.md"), report);
console.log(report.split("\n## ")[0]);

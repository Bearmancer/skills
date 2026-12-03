// bun fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>   env: CONC=1 DELAY=1500 LIMIT=0
// roster.json: array of { name }. Writes <outdir>/<site>.json, merging into any existing file; only ok rows are kept, so a rerun fetches only what is missing.
import fs from "node:fs";
import path from "node:path";
const [site, ROSTER, OUT] = process.argv.slice(2);
const CONC = Number(process.env.CONC || 1),
	DELAY = Number(process.env.DELAY || 1500),
	LIMIT = Number(process.env.LIMIT || 0);
const slug = (name, lower) =>
	name.trim().split(/\s+/).map((s) => s[0].toUpperCase() + (lower ? s.slice(1).toLowerCase() : s.slice(1))).join("_");
const SITES = {
	freeones: {
		url: (n) => `https://www.freeones.com/${slug(n, true)}/bio`,
		parse: (t) => {
			const g = (re) => t.match(re)?.[1] ?? null;
			return {
				boobs: g(/Boobs\s+(fake|natural)/i)?.toLowerCase() ?? null,
				cup: g(/Cup ([A-Z]{1,3})(?![\w/])/),
				bra: g(/Bra ([\dA-Z]+)\b/),
				bustCm: g(/Bust ([\d.]+) cm/),
				heightCm: g(/Height ([\d.]+) cm/),
			};
		},
	},
	babepedia: {
		url: (n) => `https://www.babepedia.com/babe/${slug(n)}`,
		parse: (t) => ({
			boobs: t.match(/Boobs:\s*(Real|Natural|Fake|Enhanced)/i)?.[1].toLowerCase() ?? null,
			bra: t.match(/Bra\/cup size:\s*([\dA-Z]+)/i)?.[1] ?? null,
		}),
	},
};
const cfg = SITES[site];
if (!cfg || !ROSTER || !OUT) {
	throw new Error("usage: bun fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>");
}
const FILE = path.join(OUT, `${site}.json`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let until = 0;
async function get(url, tries = 10) {
	let wait = 3000;
	for (let i = 0; i < tries; i++) {
		if (until > Date.now()) await sleep(until - Date.now());
		let r;
		try {
			r = await fetch(url, {
				headers: { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) roster-research/1.0" },
			});
		} catch (e) {
			if (i === tries - 1) throw e;
			await sleep(wait);
			continue;
		}
		if (r.ok) return await r.text();
		if (r.status === 404) return null;
		if (![429, 500, 502, 503, 504].includes(r.status) || i === tries - 1) throw new Error(`${r.status} ${url}`);
		const w = Math.min(Math.max(Number(r.headers.get("retry-after")) * 1000 || 0, wait), 120000);
		until = Math.max(until, Date.now() + w);
		console.error(`  ${r.status} backoff ${Math.round(w / 1000)}s (try ${i + 1}/${tries})`);
		wait = Math.min(wait * 2, 120000);
	}
}
const names = [...new Set(JSON.parse(fs.readFileSync(ROSTER, "utf8")).map((p) => p.name))];
const have = new Map();
if (fs.existsSync(FILE)) { for (const r of JSON.parse(fs.readFileSync(FILE, "utf8"))) if (r.ok) have.set(r.name, r); }
let todo = names.filter((n) => !have.has(n));
if (LIMIT) todo = todo.slice(0, LIMIT);
const save = () => fs.writeFileSync(FILE, JSON.stringify([...have.values()], null, 1));
const failed = new Map();
let next = 0, done = 0;
async function worker() {
	for (let i = next++; i < todo.length; i = next++) {
		const name = todo[i], url = cfg.url(name);
		try {
			const html = await get(url);
			have.set(name, {
				name,
				url,
				ok: true,
				found: !!html,
				...cfg.parse(html ? html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ") : ""),
			});
		} catch (e) {
			failed.set(name, String(e?.message ?? e));
		}
		const r = have.get(name);
		console.error(
			`[${++done}/${todo.length}] fail ${failed.size} | ${name} -> ${
				failed.has(name)
					? "FAIL " + failed.get(name)
					: !r.found
					? "404"
					: `${r.boobs ?? "-"} ${r.cup ?? r.bra ?? "-"}`
			}`,
		);
		if (done % 10 === 0) save();
		await sleep(DELAY);
	}
}
await Promise.all(Array.from({ length: Math.min(CONC, todo.length) }, worker));
save();
const all = [...have.values()];
console.log(
	JSON.stringify(
		{
			site,
			roster: names.length,
			targeted: todo.length,
			ok: all.length,
			missing: names.length - all.length,
			failedThisRun: failed.size,
			found: all.filter((r) => r.found).length,
			parsed: all.filter((r) => r.boobs).length,
			failed: [...failed],
		},
		null,
		1,
	),
);

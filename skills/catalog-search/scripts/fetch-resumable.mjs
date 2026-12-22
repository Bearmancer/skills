// Fetches one bio page per roster name into <outdir>/<site>.json. Run it again to fetch only what is missing.
//   bun fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>
// env: DELAY=1500 (ms after each page), LIMIT=0 (names in this run, 0 for all), CONC=1 (pages at once).
//   Leave DELAY and CONC as they are for a full roster: both sites answered 429 within a few hundred pages at 100 to
//   300 ms with 2 to 4 at once, and a retry at that rate got nothing. The defaults did over a thousand with no failure.
// Row: name, url (asked), page (where it landed), ok, found, then the site's fields. Only answered pages are saved:
//   found false is the site saying that it has no such page. A row for another url, or from before `page`, is fetched again.
// Exit: 0 every name in this run answered, 1 some failed (the summary has them) or no name had a page, 2 wrong call.
// A new site is one more SITES entry, and a change to cups.mjs before its values reach the report.
import fs from "node:fs";
import path from "node:path";
import { readJson, readRoster, stop } from "./shared.mjs";

const [site, ROSTER, OUT] = process.argv.slice(2);
const CONC = Number(process.env.CONC || 1), DELAY = Number(process.env.DELAY || 1500);
const LIMIT = Number(process.env.LIMIT || 0);
const TRIES = 10, MAX_WAIT = 120_000, GIVE_UP_AFTER = 3;

const first = (text, re) => text.match(re)?.[1] ?? null;
const SITES = {
	freeones: {
		// The site is on WordPress: accents, dots and apostrophes go, and what is left is joined with hyphens.
		url: (name) => {
			const plain = name.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(
				/[^\p{L}\p{N}\s_-]/gu,
				"",
			);
			return `https://www.freeones.com/${encodeURIComponent(plain.trim().replace(/[\s-]+/g, "-"))}/bio/`;
		},
		absent: () => false,
		isBio: (title) => /\bbio\b/i.test(title),
		parse: (t) => ({
			boobs: first(t, /\bBoobs (fake|natural)\b/),
			cup: first(t, /\bCup ([A-Z]{1,4})(?![\w/])/),
			bra: first(t, /\bBra (\d*[A-Z]+)(?![\w/])/),
			bustCm: first(t, /\bBust ([\d.]+) cm/),
			heightCm: first(t, /\bHeight ([\d.]+) cm/),
		}),
	},
	babepedia: {
		// Case and punctuation stay (A.J._Applegate). An alias lands on the main name's page.
		url: (name) => {
			const words = name.split(/\s+/).map((w) => w[0].toUpperCase() + w.slice(1));
			return `https://www.babepedia.com/babe/${encodeURIComponent(words.join("_"))}`;
		},
		// An unknown name is no 404: it is sent to the search page, which lists other people.
		absent: (title, page) => new URL(page).pathname.startsWith("/search/") || /search results/i.test(title),
		isBio: (title, page) => new URL(page).pathname.startsWith("/babe/") && /babepedia/i.test(title),
		parse: (t) => {
			const flag = t.match(/\bBoobs:\s*(Real|Natural|Fake|Enhanced)(?:\/\w+)?(?:\s*\(([^)]*)\))?/i);
			return {
				boobs: flag?.[1].toLowerCase() ?? null,
				boobsNote: flag?.[2]?.trim() || null,
				bra: first(t, /\bBra\/cup size:\s*(\d*[A-Z]+)(?![\w/])/i),
			};
		},
	},
};
const cfg = SITES[site];
if (!cfg || !ROSTER || !OUT) stop("usage: bun fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const textOf = (html) =>
	html.replace(/<(script|style)\b[\s\S]*?<\/\1\s*>/gi, " ").replace(/<[^>]+>/g, " ").replace(/&nbsp;|&#160;/g, " ")
		.replace(/\s+/g, " ");

let until = 0; // one site-wide pause that every worker keeps
async function get(url) {
	for (let i = 1, wait = 3000;; i++, wait = Math.min(wait * 2, MAX_WAIT)) {
		if (until > Date.now()) await sleep(until - Date.now());
		let why, retryAfter = 0;
		try {
			const r = await fetch(url, {
				headers: { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) roster-research/1.0" },
				signal: AbortSignal.timeout(60_000),
			});
			if (r.ok) return { html: await r.text(), page: r.url || url };
			if (r.status === 404) return { html: "", page: r.url || url };
			why = String(r.status);
			if (![429, 500, 502, 503, 504].includes(r.status)) i = TRIES;
			retryAfter = Number(r.headers.get("retry-after")) * 1000 || 0;
		} catch (e) {
			why = String(e?.message ?? e);
		}
		if (i >= TRIES) throw new Error(why);
		const pause = Math.min(Math.max(retryAfter, wait), MAX_WAIT);
		until = Math.max(until, Date.now() + pause);
		console.error(`  ${why}: waiting ${Math.round(pause / 1000)} s (try ${i} of ${TRIES})`);
	}
}

async function bio(name) {
	const url = cfg.url(name), { html, page } = await get(url);
	const title = textOf(first(html, /<title[^>]*>([\s\S]*?)<\/title>/i) ?? "").trim();
	const found = html !== "" && !cfg.absent(title, page);
	// A wall answers 200 too. Saved as a page with no values, it would never be fetched again.
	if (found && !cfg.isBio(title, page)) throw new Error(`no bio page: "${title.slice(0, 80)}"`);
	return { name, url, page, ok: true, found, ...cfg.parse(found ? textOf(html) : "") };
}

const names = [...new Set(readRoster(ROSTER))];
fs.mkdirSync(OUT, { recursive: true });
const FILE = path.join(OUT, `${site}.json`);
const rows = new Map(fs.existsSync(FILE) ? readJson(FILE).map((r) => [r.name, r]) : []);
const answered = (name) => {
	const r = rows.get(name);
	return Boolean(r?.ok && r.page && r.url === cfg.url(name));
};
const save = () => {
	fs.writeFileSync(`${FILE}.tmp`, JSON.stringify([...rows.values()], null, 1));
	fs.renameSync(`${FILE}.tmp`, FILE);
};

const missing = names.filter((n) => !answered(n)), todo = LIMIT ? missing.slice(0, LIMIT) : missing;
const failed = new Map();
let next = 0, done = 0, inARow = 0, pages = 0;
async function worker() {
	while (next < todo.length && inARow < GIVE_UP_AFTER) {
		const name = todo[next++];
		let said;
		try {
			const r = await bio(name);
			rows.set(name, r);
			inARow = 0;
			pages += r.found;
			said = r.found ? `${r.boobs ?? "-"} ${r.cup ?? r.bra ?? "-"}` : "no such page";
		} catch (e) {
			failed.set(name, String(e?.message ?? e));
			inARow++;
			said = `FAILED ${failed.get(name)}`;
		}
		console.error(`[${++done}/${todo.length}] ${name}: ${said}`);
		if (done % 10 === 0) save();
		await sleep(DELAY);
	}
}
await Promise.all(Array.from({ length: Math.min(CONC, todo.length) }, worker));
save();
if (inARow >= GIVE_UP_AFTER) {
	console.error(`stopped: ${inARow} failures in a row, so the site is not answering this route`);
}
// Ten names and not one page is more likely a changed address than ten absent people.
const noPages = todo.length - failed.size >= 10 && !pages;
if (noPages) console.error(`no name had a page: open ${cfg.url(todo[0])} and check the url form in SITES`);

const have = names.filter(answered).map((n) => rows.get(n));
console.log(JSON.stringify(
	{
		site,
		roster: names.length,
		answered: have.length,
		missing: names.length - have.length,
		found: have.filter((r) => r.found).length,
		withFlag: have.filter((r) => r.boobs).length,
		failed: Object.fromEntries(failed),
	},
	null,
	1,
));
process.exitCode = failed.size || noPages ? 1 : 0;

// Fetches one bio page per roster name into <outdir>/<site>.json. Run it again to fetch only what is missing.
//   bun fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>
// env: DELAY=1500 (ms after each page), LIMIT=0 (names in this run, 0 for all), CONC=1 (pages at once).
//   Leave DELAY and CONC as they are for a full roster: both sites answered 429 within a few hundred pages at 100 to
//   300 ms with 2 to 4 at once, and Babepedia gave nothing to a retry at that rate. The defaults did over a thousand
//   pages with no failure.
// Row: name, url (asked), page (where it landed), ok, found, then the site's fields. found false is the site saying that
//   it has no such page; ok false is no answer. A row that is not ok, is for another url or lacks `page` is fetched again.
// Exit: 0 every name in this run answered; 1 some failed, or nothing at all came back, which points at a changed site
//   (stderr and the summary say which); 2 wrong call, setting or input. Read stderr after a 0 too: it warns when few
//   names have a value.
// A new site is one more SITES entry, and a change to cups.mjs before its values reach the report.
import fs from "node:fs";
import path from "node:path";
import { isAnswer, readRoster, readSite, stop } from "./shared.mjs";

const [site, ROSTER, OUT] = process.argv.slice(2);
/** A whole number from the environment. Anything else would skip names or drop the pause without a word. */
const setting = (key, otherwise, least) => {
	const n = Number(process.env[key] || otherwise);
	return Number.isInteger(n) && n >= least
		? n
		: stop(`${key}=${process.env[key]}: give a whole number from ${least}`);
};
const CONC = setting("CONC", 1, 1), DELAY = setting("DELAY", 1500, 0), LIMIT = setting("LIMIT", 0, 0);
const TRIES = 10, NETWORK_TRIES = 4, MAX_WAIT = 120_000, GIVE_UP_AFTER = 3;

const textOf = (html) => html.replace(/<[^>]+>/g, " ").replace(/&nbsp;|&#160;/g, " ").replace(/\s+/g, " ").trim();
/** The first value of a bio row that fits `re`: a row is an element holding only the label, then one with the value. */
function field(html, label, re) {
	const row = new RegExp(`>\\s*${label}\\s*</\\w+>\\s*<(\\w+)[^>]*>([\\s\\S]*?)</\\1>`, "g");
	for (const [, , value] of html.matchAll(row)) {
		const fits = textOf(value).match(re);
		if (fits) return fits;
	}
	return null;
}
/** The real-or-fake flag, and whatever else its value says. A wording that is not known goes into the note, never away. */
function flag(html, label) {
	const text = field(html, label, /^.+$/)?.[0] ?? "";
	if (/^(n\/a|unknown|-)?$/i.test(text)) return { boobs: null, boobsNote: null };
	const known = text.match(/^(real\/natural|fake\/enhanced|real|natural|fake|enhanced)(?![\w/])(.*)$/i);
	if (!known) return { boobs: null, boobsNote: text };
	const rest = known[2].replace(/^[\s:,;–-]+/, "").replace(/^\((.*)\)$/, "$1").trim();
	return { boobs: known[1].split("/")[0].toLowerCase(), boobsNote: rest || null };
}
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
		parse: (html) => ({
			...flag(html, "Boobs"),
			cup: field(html, "Cup", /^([A-Z]{1,4})$/)?.[1] ?? null,
			bra: field(html, "Bra", /^(\d*[A-Z]+)$/)?.[1] ?? null,
			bustCm: field(html, "Bust", /^([\d.]+) cm$/)?.[1] ?? null,
			heightCm: field(html, "Height", /^([\d.]+) cm$/)?.[1] ?? null,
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
		parse: (html) => {
			return {
				...flag(html, "Boobs:"),
				bra: field(html, "Bra/cup size:", /^(\d*[A-Z]+)(?![\w/])/i)?.[1] ?? null,
			};
		},
	},
};
const cfg = SITES[site];
if (!cfg || !ROSTER || !OUT) stop("usage: bun fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let until = 0; // one site-wide pause that every worker keeps
let halt = ""; // why the run ends before the roster does
async function get(url) {
	for (let i = 1, wait = 3000;; i++, wait = Math.min(wait * 2, MAX_WAIT)) {
		if (until > Date.now()) await sleep(until - Date.now());
		let why, retryAfter = 0, tries = TRIES;
		try {
			const r = await fetch(url, {
				headers: { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) roster-research/1.0" },
				signal: AbortSignal.timeout(60_000),
			});
			if (r.ok) return { html: await r.text(), page: r.url || url };
			if (r.status === 404) return { html: null, page: r.url || url };
			why = String(r.status);
			if (![429, 500, 502, 503, 504].includes(r.status)) tries = 1;
			retryAfter = Number(r.headers.get("retry-after")) * 1000 || 0;
			if (retryAfter > MAX_WAIT) {
				halt = `the site asks to wait ${Math.round(retryAfter / 60_000)} min: run this again after that`;
				tries = 1;
			}
		} catch (e) {
			why = String(e?.message ?? e);
			tries = NETWORK_TRIES;
		}
		if (i >= tries) throw new Error(why);
		const pause = Math.min(Math.max(retryAfter, wait), MAX_WAIT);
		until = Math.max(until, Date.now() + pause);
		console.error(`  ${why}: waiting ${Math.round(pause / 1000)} s (try ${i} of ${tries})`);
	}
}

async function bio(name) {
	const url = cfg.url(name), { html, page } = await get(url);
	const title = textOf(html?.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] ?? "");
	const found = html !== null && !cfg.absent(title, page);
	// A wall answers 200 too, or an empty page. Saved as a bio with no values, it would never be fetched again.
	if (found && !cfg.isBio(title, page)) throw new Error(`no bio page: "${title.slice(0, 80)}"`);
	return {
		name,
		url,
		page,
		ok: true,
		found,
		...cfg.parse(found ? html.replace(/<(script|style)\b[\s\S]*?<\/\1\s*>/gi, "") : ""),
	};
}

const names = [...new Set(readRoster(ROSTER))];
fs.mkdirSync(OUT, { recursive: true });
const FILE = path.join(OUT, `${site}.json`);
const rows = new Map(fs.existsSync(FILE) ? readSite(FILE).map((r) => [r.name, r]) : []);
const answered = (name) => {
	const r = rows.get(name);
	return isAnswer(r) && r.url === cfg.url(name);
};
const save = () => {
	fs.writeFileSync(`${FILE}.tmp`, JSON.stringify([...rows.values()], null, 1));
	fs.renameSync(`${FILE}.tmp`, FILE);
};

// Names that failed before go last, the longest ago first, so that a few bad ones cannot keep every run from the rest.
const order = [...rows.keys()];
const turn = (name) => (rows.get(name)?.ok === false ? order.indexOf(name) : -1);
const missing = names.filter((n) => !answered(n)).map((n) => [n, turn(n)]).sort((a, b) => a[1] - b[1]).map(([n]) => n);
const todo = LIMIT ? missing.slice(0, LIMIT) : missing;
const failed = new Map();
let next = 0, done = 0, inARow = 0;
async function worker() {
	while (next < todo.length && !halt) {
		const name = todo[next++];
		let said;
		try {
			const r = await bio(name);
			rows.set(name, r);
			inARow = 0;
			said = r.found ? `${r.boobs ?? "-"} ${r.cup ?? r.bra ?? "-"}` : "no such page";
		} catch (e) {
			failed.set(name, String(e?.message ?? e));
			rows.delete(name); // so that it moves to the end
			rows.set(name, { name, url: cfg.url(name), ok: false, why: failed.get(name) });
			if (++inARow >= GIVE_UP_AFTER) {
				halt ||= `${inARow} failures in a row, so the site is not answering this route`;
			}
			said = `FAILED ${failed.get(name)}`;
		}
		console.error(`[${++done}/${todo.length}] ${name}: ${said}`);
		if (done % 10 === 0) save();
		await sleep(DELAY);
	}
}
await Promise.all(Array.from({ length: Math.min(CONC, todo.length) }, worker));
// A run with nothing to fetch leaves the file alone, so its modified time is that of the last fetch.
if (todo.length) save();
if (halt) console.error(`stopped: ${halt}`);
const have = names.filter(answered).map((n) => rows.get(n)), found = have.filter((r) => r.found);
// Ten names with nothing are more likely a changed site than ten people without a page or a value.
const changed = have.length >= 10 && !found.length
	? `no name has a page: open ${cfg.url(names[0])} and check the url form in SITES`
	: found.length >= 10 && !found.some((r) => r.boobs || r.bra)
	? `no page has a value: open ${
		found[0].page
	} and check parse in SITES, then delete ${FILE} so that every page is read again`
	: "";
if (changed) console.error(changed);
// Fewer than half can be true, for a Japanese roster on FreeOnes for one, so this only warns.
const flagged = found.filter((r) => r.boobs), few = (some, all) => have.length >= 10 && some.length * 2 < all.length;
const thin = few(found, have) ? "a page" : few(flagged, found) ? "a real-or-fake flag" : "";
if (thin && !changed) {
	console.error(`few names have ${thin}: open two of the others by hand to see whether the site has changed`);
}

console.log(JSON.stringify(
	{
		site,
		roster: names.length,
		answered: have.length,
		missing: names.length - have.length,
		found: found.length,
		withFlag: flagged.length,
		failed: Object.fromEntries(failed),
	},
	null,
	1,
));
process.exitCode = failed.size || changed ? 1 : 0;

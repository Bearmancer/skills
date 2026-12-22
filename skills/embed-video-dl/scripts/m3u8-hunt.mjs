// First look at a page that embeds a video: prints what its source gives away.
// usage: bun m3u8-hunt.mjs <page-url, or the path or file:/// URL of saved HTML>
// prints: manifest and file URLs, the addresses that players and frames load, base64 scripts (WP Rocket's lazy load)
// with the URLs inside them, and player markers.
// SKILL.md step 2 says what to do with each line. A relative address in saved HTML is printed as it stands.
// An empty result prints "0 candidates", a refused page "BLOCKED", another error its status; each exits 1. Keep that in
// an edit: an empty run is never silent.
import fs from "node:fs";
import { base64Scripts, embedUrl, get, pox, resolve, text, unescapeSource } from "./page.mjs";

const target = Bun.argv[2];
if (!target) {
	console.log("usage: bun m3u8-hunt.mjs <page-url, or the path or file:/// URL of saved HTML>");
	process.exit(2);
}

function saved(address) {
	const file = address.replace(/^file:\/+/i, process.platform === "win32" ? "" : "/");
	return fs.readFileSync(fs.existsSync(file) ? file : decodeURIComponent(file));
}

// A media extension counts at the end of a name, or before a token: film.mp4.jpg and film.mp4/1.jpg are pictures, and
// film.mp4/master.m3u8 a manifest.
function isMedia(url) {
	const path = url.replace(/^(?:https?:)?\/\/[^/?#]*/i, "").split(/[?#]/)[0];
	return /[^/*]\.(?:m3u8|mpd|mp4)(?:$|_|[^\w./]|\/(?!.*\.(?:m3u8|mpd|mp4|ts|jpe?g|png|webp|gif|svg|vtt|srt|js|css)$))/i
		.test(path);
}

function mediaUrls(source, base) {
	const absolute = [...source.matchAll(/https?:\/\/(?:(?!,\[|[,;|]https?:)[^\s"'`<>\\])+/gi)]
		.map(m => m[0].replace(/[),;.\]}]{1,9}$/, ""));
	const inQuery = absolute.filter(u => URL.canParse(u)).flatMap(u =>
		[...new URL(u).searchParams.values()].filter(isMedia).map(v => /^(?:https?:)?\/\//i.test(v) ? v : u)
	);
	const relative = [...source.matchAll(/(["'`])((?!https?:)[^\s"'`<>\\]+)\1/gi)].map(m => m[2]).filter(u =>
		!u.includes("://")
	);
	return [...[...absolute, ...relative].filter(isMedia), ...inQuery].map(u => resolve(u, base));
}

let page;
try {
	page = /^https?:/i.test(target) ? await get(target) : { ok: true, body: saved(target) };
} catch (e) {
	console.log(`0 candidates: ${e.message}`);
	process.exit(1);
}
const html = text(page.body);
const source = unescapeSource(html);
const base = resolve(source.match(/<base\s[^>]*?href\s*=\s*["']([^"']+)/i)?.[1] ?? "", page.url);
const scripts = base64Scripts(html);

const out = [source, ...scripts.map(unescapeSource)].flatMap(s => mediaUrls(s, base));
const embed = embedUrl(html, base);
if (embed) out.push(`embed> ${embed}`);
for (const [tag, name] of html.replace(/\\(["'/])/g, "$1").matchAll(/<(iframe|embed|video|source)\s[^>]{0,4000}>/gi)) {
	for (const m of tag.matchAll(/\s(?:data-[\w-]*)?src\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))/gi)) {
		const src = unescapeSource(m[1] ?? m[2] ?? m[3]).trim();
		if (!src || /^(?:about|blob|data|javascript):/i.test(src) || out.includes(resolve(src, base))) continue;
		out.push(`${/iframe|embed/i.test(name) ? "iframe" : "video"}> ${resolve(src, base)}`);
	}
}
for (const js of scripts) {
	for (const m of unescapeSource(js).matchAll(/https?:\/\/[^"'\s]+/g)) out.push(`b64> ${m[0]}`);
	const line = js.replace(/\s+/g, " ");
	out.push(`b64js> ${line.slice(0, 300)}${line.length > 300 ? ` [${line.length - 300} characters cut]` : ""}`);
}
if (pox(html)) out.push("marker> pox");
for (const marker of ["data-mpu=", "jwplayer(", "play-button", "api/play/", "eval(function(p,a,c,k"]) {
	if (html.includes(marker)) out.push(`marker> ${marker}`);
}

const challenge = page.headers?.get("cf-mitigated") === "challenge"
	|| /<title>\s*just a moment|_cf_chl_opt/i.test(html);
if (challenge || [401, 403, 429, 503].includes(page.status)) {
	out.unshift(
		`BLOCKED: ${page.status ? `HTTP ${page.status}` : "saved page"}${challenge ? ", Cloudflare challenge" : ""}`,
	);
} else if (!page.ok) out.unshift(`HTTP ${page.status}`);
else if (!out.length) out.push("0 candidates");
console.log([...new Set(out)].join("\n"));
process.exitCode = /^(?:BLOCKED|HTTP |0 candidates)/.test(out[0]) ? 1 : 0;

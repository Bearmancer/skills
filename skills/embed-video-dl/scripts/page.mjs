// What the .mjs scripts share: a fetch that reports its status, and the reading of a page's source.
const TRIES = 3;
const IDLE_MS = 60_000;

// A dropped connection, a stall, a 429 and a 5xx are tried again. Any other status goes to the caller, which reports it.
export async function get(url, referer) {
	const headers = {
		"user-agent": "Mozilla/5.0",
		...(referer && { referer: new URL(referer).href.replace(/#.*/, "") }),
	};
	const target = new URL(url).href;
	for (let tried = 1;; tried++) {
		const abort = new AbortController();
		let timer, wait = tried;
		const alive = () => {
			clearTimeout(timer);
			timer = setTimeout(() => abort.abort(new Error(`no data for ${IDLE_MS / 1000} s`)), IDLE_MS);
		};
		try {
			alive();
			const r = await fetch(target, { headers, signal: abort.signal });
			const chunks = [];
			for await (const chunk of r.body ?? []) {
				alive();
				chunks.push(chunk);
			}
			if (tried === TRIES || (r.status !== 429 && r.status < 500)) {
				return {
					ok: r.ok,
					status: r.status,
					url: r.url || target,
					headers: r.headers,
					body: Buffer.concat(chunks),
				};
			}
			wait = Math.min(Number(r.headers.get("retry-after")) || tried, 30);
		} catch (e) {
			if (tried === TRIES) throw new Error(`${e.message} (${target})`);
		} finally {
			clearTimeout(timer);
		}
		await Bun.sleep(wait * 1000);
	}
}

// PowerShell 5.1 saves a page as UTF-16 with a byte order mark.
export const text = body => new TextDecoder(body[0] === 0xff && body[1] === 0xfe ? "utf-16le" : "utf-8").decode(body);

const NAMED = { amp: "&", quot: "\"", apos: "'", lt: "<", gt: ">" };
const char = (code, raw) => code <= 0x10ffff ? String.fromCodePoint(code) : raw;

// Undoes the two ways a page escapes a URL: HTML entities (&amp;) and JavaScript escapes (\/ and \u0026).
export const unescapeSource = source =>
	source
		.replace(/&(?:(amp|quot|apos|lt|gt)|#(\d+)|#x([0-9a-f]+));/gi, (raw, name, dec, hex) =>
			name ? NAMED[name.toLowerCase()] : char(dec ? Number(dec) : parseInt(hex, 16), raw))
		.replace(/\\u([0-9a-f]{4})/gi, (_, hex) =>
			String.fromCharCode(parseInt(hex, 16)))
		.replace(/\\(["'/])/g, "$1");

// The scripts that WP Rocket's lazy load hides as base64 data URLs.
export const base64Scripts = html =>
	[...html.matchAll(/data:(?:text|application)\/(?:x-)?javascript[^,"'\s]*;base64,([A-Za-z0-9+/=]+)/gi)]
		.map(m => Buffer.from(m[1], "base64").toString());

export function resolve(url, base) {
	try {
		return new URL(url, base).href;
	} catch {
		return url;
	}
}

// The embed that a click-to-load player opens: `defaultUrl`, in the page or in one of its base64 scripts.
export function embedUrl(html, base) {
	for (const source of [...base64Scripts(html), html]) {
		for (const m of unescapeSource(source).matchAll(/\bdefaultUrl["']?\s*[=:]\s*(["'])(.*?)\1/g)) {
			if (m[2].includes("/")) return resolve(m[2], base);
		}
	}
}

// The two strings that mark a videplay embed; videplay-decrypt.mjs explains them.
export const pox = html => html.match(/\bpox\s*=\s*["']([^"']+)/)?.[1];
export const dp = html => html.match(/\bdp\s*=\s*["']([^"']+)/)?.[1];

// Prints the HLS manifest URL of a videplay embed.
// usage: bun videplay-decrypt.mjs <embed-url like https://x.videplay.us/x/<id>, or a javcc.me page-url>
//
// The embed carries two strings, pox and dp, and decrypts them with CryptoJS:
// 1. Passphrase: the text between the two "+" of pox, without its first character.
// 2. dp: base64 of a JSON object {ct, iv, s}. Parse it as JSON: its "/" are escaped, so a regex reads ct wrong.
// 3. Key and IV: CryptoJS passphrase mode, which is OpenSSL's EVP_BytesToKey with MD5 and the salt s (hex).
//    D1 = MD5(pass + salt), Dn = MD5(Dn-1 + pass + salt); 32 bytes of key, then 16 of IV. The iv in dp works too.
// 4. AES-256-CBC over ct (base64). The plaintext is the manifest URL, as a JSON string.
// The page may also hold the URL as plain text; that is the fallback here.
//
// An empty result prints "0 candidates" with the reason and exits 1. Keep that in an edit: an empty run is never silent.
import crypto from "node:crypto";
import { dp, embedUrl, get, pox, text, unescapeSource } from "./page.mjs";

function decrypt(html) {
	const pass = pox(html).split("+")[1].slice(1);
	const j = JSON.parse(Buffer.from(dp(html), "base64").toString());
	const salt = Buffer.from(j.s, "hex");
	let d = Buffer.alloc(0), prev = Buffer.alloc(0);
	while (d.length < 48) {
		prev = crypto.createHash("md5").update(Buffer.concat([prev, Buffer.from(pass), salt])).digest();
		d = Buffer.concat([d, prev]);
	}
	for (const iv of [d.subarray(32, 48), Buffer.from(j.iv ?? "", "hex")]) {
		try {
			const a = crypto.createDecipheriv("aes-256-cbc", d.subarray(0, 32), iv);
			const out = Buffer.concat([a.update(Buffer.from(j.ct, "base64")), a.final()]).toString();
			const url = unescapeSource(out).match(/https?:\/\/[^"'\s]+/)?.[0];
			if (url) return url;
		} catch {}
	}
}

const plainUrl = html =>
	unescapeSource(html).match(/https?:\/\/(?:(?!https?:)[^"'\s<>])*?(?:v|vod)-master\.m3u8[^"'\s<>]*/)?.[0];

// Takes the embed, or a page whose click-to-load player opens it. Returns the manifest URL, or the reason there is none.
export async function findManifest(url) {
	let page = await get(url), html = text(page.body);
	const embed = !pox(html) && !plainUrl(html) && embedUrl(html, page.url);
	if (embed) {
		page = await get(embed, url);
		html = text(page.body);
	}
	let manifest, reason = `HTTP ${page.status}, no pox and dp`;
	if (pox(html) && dp(html)) {
		reason = "pox and dp are there but did not decrypt";
		try {
			manifest = decrypt(html);
		} catch {}
	}
	manifest ??= plainUrl(html);
	return { embed: page.url, manifest, reason: `${reason} at ${page.url}` };
}

if (import.meta.main) {
	if (!Bun.argv[2]) {
		console.log("usage: bun videplay-decrypt.mjs <embed-url, or a javcc.me page-url>");
		process.exit(2);
	}
	try {
		const { manifest, reason } = await findManifest(Bun.argv[2]);
		console.log(manifest ?? `0 candidates: ${reason}`);
		process.exitCode = manifest ? 0 : 1;
	} catch (e) {
		console.log(`0 candidates: ${e.message}`);
		process.exitCode = 1;
	}
}

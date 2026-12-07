// videplay/videplay.us embed decrypt — SOLVED recipe (see lab LEDGER F15)
// usage: bun videplay-decrypt.mjs <embed-url like https://x.videplay.us/x/<id>>
// prints the resolved HLS manifest URL. Falls back to the page's plain-text m3u8 regex.
const html = await (await fetch(Bun.argv[2])).text();
const crypto = require("crypto");
const pox = html.match(/let pox = '([^']+)'/)?.[1];
const dp = html.match(/let dp = '([^']+)'/)?.[1];
const plain = html.match(/https:\/\/[^"']*?v-master\.m3u8\/[A-Za-z0-9+/=]+/)?.[0];
const urls = [];
if (pox && dp) {
	const pass = pox.split("+")[1].slice(1);
	const j = JSON.parse(Buffer.from(dp, "base64").toString());
	const salt = Buffer.from(j.s, "hex");
	let d = Buffer.alloc(0), prev = Buffer.alloc(0);
	while (d.length < 48) {
		prev = crypto.createHash("md5").update(Buffer.concat([prev, Buffer.from(pass), salt])).digest();
		d = Buffer.concat([d, prev]);
	}
	for (const iv of [d.subarray(32, 48), Buffer.from(j.iv, "hex")]) {
		try {
			const a = crypto.createDecipheriv("aes-256-cbc", d.subarray(0, 32), iv);
			const out = JSON.parse(Buffer.concat([a.update(Buffer.from(j.ct, "base64")), a.final()]).toString());
			if (typeof out === "string" && out.includes("http")) urls.push(out);
		} catch {}
	}
}
if (plain) urls.push(plain);
const manifest = [...new Set(urls)][0];
console.log(manifest || "0 candidates");

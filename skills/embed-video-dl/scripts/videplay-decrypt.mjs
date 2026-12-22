// Prints the HLS manifest URL of a videplay embed page.
// usage: bun videplay-decrypt.mjs <embed-url like https://x.videplay.us/x/<id>>
//
// The page carries two strings, pox and dp, and decrypts them with CryptoJS:
// 1. Passphrase: the text between the two "+" of pox, without its first character.
// 2. dp: base64 of a JSON object {ct, iv, s}. Parse it as JSON: its "/" are escaped, so a regex reads ct wrong.
// 3. Key and IV: CryptoJS passphrase mode, which is OpenSSL's EVP_BytesToKey with MD5 and the salt s (hex).
//    D1 = MD5(pass + salt), Dn = MD5(Dn-1 + pass + salt); 32 bytes of key, then 16 of IV. The iv in dp works too.
// 4. AES-256-CBC over ct (base64). The plaintext is the manifest URL as a JSON string, ready to use.
// The page may also hold the URL as plain text; that is the fallback here.
//
// videplay-dl.mjs repeats this decrypt: change both.
// An empty result prints "0 candidates". Keep that in an edit: an empty run is never silent.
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

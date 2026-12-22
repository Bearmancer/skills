// Downloads the video of a videplay embed: decrypts the manifest URL, strips the segments' stub, joins and remuxes them.
// usage: bun videplay-dl.mjs <embed-url, or a javcc.me page-url> [outdir] [maxSegments]
//
// The decrypt is the one that videplay-decrypt.mjs explains: change both.
// Every empty result prints a "0 ..." line. Keep that in an edit: an empty run is never silent.
// Each segment is MPEG-TS behind a 70-byte PNG stub, so any segment that starts with the PNG magic loses 70 bytes.
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");

const embedUrl = Bun.argv[2];
const outdir = Bun.argv[3] || ".";
const maxSegs = parseInt(Bun.argv[4] || "0", 10);
if (!embedUrl) {
	console.log("usage: bun videplay-dl.mjs <embed-url> [outdir] [maxSegments]");
	process.exit(2);
}

let html = await (await fetch(embedUrl)).text();
let pox = html.match(/let pox = '([^']+)'/)?.[1];
const dp = html.match(/let dp = '([^']+)'/)?.[1];
let plain = html.match(/https:\/\/[^"']*?(?:v|vod)-master\.m3u8\/[A-Za-z0-9+/=]+/)?.[0];
if (!pox && !dp && !plain) {
	const b64 = html.match(/data:text\/javascript;base64,([A-Za-z0-9+/=]+)/)?.[1];
	if (b64) {
		html = Buffer.from(b64, "base64").toString();
		pox = html.match(/var defaultUrl = "([^"]+)"/)?.[1];
		if (pox) {
			console.log("embed: " + pox);
			html = await (await fetch(pox)).text();
			pox = html.match(/let pox = '([^']+)'/)?.[1];
		}
	}
}
const dpm = html.match(/let dp = '([^']+)'/)?.[1];
plain = html.match(/https:\/\/[^"']*?(?:v|vod)-master\.m3u8\/[A-Za-z0-9+/=]+/)?.[0];
let manifest = plain || "";
if (pox && dpm) {
	const pass = pox.split("+")[1].slice(1);
	const j = JSON.parse(Buffer.from(dpm, "base64").toString());
	let d = Buffer.alloc(0), prev = Buffer.alloc(0);
	const salt = Buffer.from(j.s, "hex");
	while (d.length < 48) {
		prev = crypto.createHash("md5").update(Buffer.concat([prev, Buffer.from(pass), salt])).digest();
		d = Buffer.concat([d, prev]);
	}
	for (const iv of [d.subarray(32, 48), Buffer.from(j.iv, "hex")]) {
		try {
			const a = crypto.createDecipheriv("aes-256-cbc", d.subarray(0, 32), iv);
			const out = JSON.parse(Buffer.concat([a.update(Buffer.from(j.ct, "base64")), a.final()]).toString());
			if (typeof out === "string" && out.includes("http")) {
				manifest = out;
				break;
			}
		} catch {}
	}
}
if (!manifest) {
	console.log("0 manifests");
	process.exit(1);
}
console.log("manifest ok");

const master = await (await fetch(manifest)).text();
const variant = master.split("\n").find(l => l.startsWith("http"));
if (!variant) {
	console.log("0 variants");
	process.exit(1);
}
const media = await (await fetch(variant)).text();
const segs = media.split("\n").filter(l => l.startsWith("http"));
if (!segs.length) {
	console.log("0 segments");
	process.exit(1);
}
const list = maxSegs > 0 ? segs.slice(0, maxSegs) : segs;
console.log(`segments: ${list.length}${maxSegs ? ` (capped from ${segs.length})` : ""}`);

fs.mkdirSync(outdir, { recursive: true });
const STRIP = 70;
let part = 0;
const workers = Array.from({ length: 4 }, async () => {
	while (part < list.length) {
		const i = part++;
		const r = await fetch(list[i]);
		const buf = Buffer.from(await r.arrayBuffer());
		const body = buf.subarray(0, 8).toString("latin1") === "PNG\r\n\x1a\n"
				|| buf.subarray(0, 4).toString("hex") === "89504e47"
			? buf.subarray(STRIP)
			: buf;
		fs.writeFileSync(path.join(outdir, `seg-${String(i).padStart(5, "0")}.ts`), body);
		if (i % 25 === 0) console.log(`seg ${i}`);
	}
});
await Promise.all(workers);

const parts = fs.readdirSync(outdir).filter(f => /^seg-\d+\.ts$/.test(f)).sort();
const big = Buffer.concat(parts.map(f => fs.readFileSync(path.join(outdir, f))));
const tsPath = path.join(outdir, "stream.ts");
fs.writeFileSync(tsPath, big);
for (const f of parts) fs.unlinkSync(path.join(outdir, f));
console.log(`${tsPath} (${(big.length / 1e6).toFixed(1)} MB)`);
try {
	execFileSync("ffmpeg", ["-v", "error", "-i", tsPath, "-c", "copy", path.join(outdir, "stream.mp4"), "-y"]);
	console.log(path.join(outdir, "stream.mp4"));
} catch {
	console.log("ffmpeg remux skipped/failed; .ts kept");
}

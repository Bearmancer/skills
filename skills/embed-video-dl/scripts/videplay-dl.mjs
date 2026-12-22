// Downloads the video of a videplay embed: finds the manifest, takes the best variant, joins and remuxes its segments.
// usage: bun videplay-dl.mjs <embed-url, or a javcc.me page-url> <new-folder> [maxSegments, 0 = all]
//
// Keep in an edit: a run that misses a segment says which, exits 1 and leaves no partial video.
// Segments are MPEG-TS behind an image stub; "Disguised segments" in references/downloaders.md says how to find its end.
// missav-dl.py reads playlists and joins segments by the same rules: change both, and selfcheck.py runs both.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { get } from "./page.mjs";
import { findManifest } from "./videplay-decrypt.mjs";

const [url, folder, cap = ""] = Bun.argv.slice(2);
if (!url || !folder || !/^\d*$/.test(cap)) {
	console.log("usage: bun videplay-dl.mjs <embed-url, or a javcc.me page-url> <new-folder> [maxSegments, 0 = all]");
	process.exit(2);
}
const outdir = path.resolve(folder);
if (fs.existsSync(outdir) && (!fs.statSync(outdir).isDirectory() || fs.readdirSync(outdir).length)) {
	console.log(`${outdir} is not an empty folder: name a new one`);
	process.exit(2);
}
const partial = path.join(outdir, "stream.part");
const ts = path.join(outdir, "stream.ts");
const mp4 = path.join(outdir, "stream.mp4");

const attributes = line =>
	Object.fromEntries(
		[...line.matchAll(/([A-Z0-9-]+)=("[^"]*"|[^,]*)/g)].map(m => [m[1], m[2].replace(/^"|"$/g, "")]),
	);

async function playlist(address, referer, empty) {
	const r = await get(address, referer).catch(e => {
		throw new Error(`${empty}: ${e.message}`);
	});
	const lines = r.body.toString().split("\n").map(l => l.trim()).filter(Boolean);
	if (!r.ok || !lines[0]?.startsWith("#EXTM3U")) {
		throw new Error(`${empty}: HTTP ${r.status}, no playlist at ${address}`);
	}
	const keys = lines.filter(l => /^#EXT-X-(SESSION-)?KEY:/.test(l)).map(line => ({ line, ...attributes(line) }));
	const drm = keys.find(k => (k.KEYFORMAT ?? "identity") !== "identity" || k.URI?.startsWith("skd:"));
	if (drm) throw new Error(`stopped at DRM: ${drm.line}`);
	const odd = keys.find(k => k.METHOD !== "NONE")?.line ?? lines.find(l => /^#EXT-X-(MAP|BYTERANGE):/.test(l));
	if (odd) cannotJoin(address, odd);
	return { url: r.url, lines, uris: lines.filter(l => !l.startsWith("#")).map(l => new URL(l, r.url).href) };
}

function cannotJoin(address, line) {
	throw new Error(`stopped: this script cannot join ${address} because of ${line}`);
}

function bestVariant({ url: base, lines }) {
	const variants = lines.flatMap((line, i) => {
		const uri = line.startsWith("#EXT-X-STREAM-INF:") && lines.slice(i + 1).find(l => !l.startsWith("#"));
		if (!uri) return [];
		const a = attributes(line);
		const height = Number(a.RESOLUTION?.split("x")[1]) || Number(uri.match(/(\d{3,4})p/)?.[1]) || 0;
		return [{ url: new URL(uri, base).href, height, bandwidth: Number(a.BANDWIDTH) || 0, audio: a.AUDIO }];
	});
	const [best] = variants.sort((a, b) => b.height - a.height || b.bandwidth - a.bandwidth);
	const audio = lines.filter(l => l.startsWith("#EXT-X-MEDIA:")).map(line => ({ line, ...attributes(line) }))
		.filter(m => m.TYPE === "AUDIO" && best?.audio && m["GROUP-ID"] === best.audio);
	if (audio.length && audio.every(m => m.URI)) cannotJoin(base, audio[0].line);
	return best;
}

function mpegTs(body) {
	if (body.length && body.length % 188 === 0 && body.every((b, i) => i % 188 || b === 0x47)) return body;
	for (let at = body.indexOf(0x47); at !== -1; at = body.indexOf(0x47, at + 1)) {
		const packets = Math.min(5, Math.floor((body.length - at) / 188));
		if (packets < 3) return;
		if (Array.from({ length: packets }, (_, k) => body[at + 188 * k]).every(b => b === 0x47)) {
			return body.subarray(at);
		}
	}
}

try {
	const { embed, manifest, reason } = await findManifest(url);
	if (!manifest) throw new Error(`0 manifests: ${reason}`);
	console.log(`manifest: ${manifest}`);

	let media = await playlist(manifest, embed, "0 variants");
	if (!media.lines.some(l => l.startsWith("#EXTINF"))) {
		const best = bestVariant(media);
		if (!best) throw new Error(`0 variants in ${manifest}`);
		console.log(`variant: ${best.height || "?"}p ${best.url}`);
		media = await playlist(best.url, embed, "0 segments");
	}
	if (!media.lines.includes("#EXT-X-ENDLIST")) {
		console.log("warning: the playlist has no end mark, so it may be live or cut short");
	}
	const list = media.uris.slice(0, Number(cap) || undefined);
	if (!list.length) throw new Error(`0 segments in ${media.url}`);
	console.log(`segments: ${list.length} of ${media.uris.length}`);

	const segment = async i => {
		const r = await get(list[i], embed).catch(e => {
			throw new Error(`failed at segment ${i + 1} of ${list.length}: ${e.message}`);
		});
		const body = r.ok && mpegTs(r.body);
		if (!body) {
			const why = r.ok
				? `not MPEG-TS, starts with ${JSON.stringify(r.body.toString("latin1", 0, 16))}`
				: `HTTP ${r.status}`;
			throw new Error(`failed at segment ${i + 1} of ${list.length}: ${why} at ${list[i]}`);
		}
		return body;
	};
	fs.mkdirSync(outdir, { recursive: true });
	const running = [];
	for (let done = 0, next = 0; done < list.length; done++) {
		while (next < list.length && running.length < 4) {
			const download = segment(next++);
			download.catch(() => {});
			running.push(download);
		}
		fs.appendFileSync(partial, await running.shift());
		if (done % 25 === 24) console.log(`segment ${done + 1}`);
	}
	fs.renameSync(partial, ts);
	console.log(`downloaded ${list.length}/${list.length}`);
	console.log(`${ts} (${(fs.statSync(ts).size / 1e6).toFixed(1)} MB)`);
} catch (e) {
	if (fs.existsSync(partial)) fs.rmSync(partial);
	console.log(e.message);
	process.exit(1);
}

const remux = path.join(outdir, "stream.part.mp4");
try {
	execFileSync(
		"ffmpeg",
		["-v", "error", "-y", "-i", ts, "-map", "0:v", "-map", "0:a?", "-c", "copy", remux],
		{ stdio: ["ignore", "ignore", "pipe"], maxBuffer: Infinity },
	);
	fs.renameSync(remux, mp4);
	console.log(mp4);
} catch (e) {
	fs.rmSync(remux, { force: true });
	if (e.code === "ENOENT") {
		console.log("no ffmpeg on PATH: stream.ts kept, no stream.mp4");
	} else {
		console.log(
			`failed at the remux, stream.ts kept: ${e.stderr?.toString().trim().split("\n").at(-1) || e.message}`,
		);
		process.exitCode = 1;
	}
}

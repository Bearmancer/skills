// First look at a page that embeds a video: prints what its source gives away.
// usage: bun m3u8-hunt.mjs <page-url, or file:///full/path of saved HTML>
// prints: manifest and file URLs, base64 scripts (WP Rocket's lazy load) with the URLs inside them, and player markers.
// SKILL.md step 2 says what to do with each line.
// An empty result prints "0 candidates", or "BLOCKED" on a Cloudflare challenge. Keep that in an edit: an empty run is never silent.
const html = await (await fetch(Bun.argv[2], { headers: { "user-agent": "Mozilla/5.0" } })).text();
const out = [];
for (const m of html.matchAll(/https?:\/\/[^"'`\s\\]*?\.(?:m3u8|mp4|mpd)\/?[A-Za-z0-9+/=]*/g)) out.push(m[0]);
for (const m of html.matchAll(/data:text\/javascript;base64,([A-Za-z0-9+/=]+)/g)) {
	try {
		const js = Buffer.from(m[1], "base64").toString();
		for (const u of js.matchAll(/https?:\/\/[^"'\s]+/g)) out.push("b64> " + u[0]);
		out.push("b64js> " + js.replace(/\s+/g, " ").slice(0, 300));
	} catch {}
}
for (const marker of ["let pox", "data-mpu=", "jwplayer(", "play-button", "api/play/"]) {
	if (html.includes(marker)) out.push("marker> " + marker);
}
console.log(
	[...new Set(out)].join("\n") || (/just a moment|challenge-platform/i.test(html)
		? "BLOCKED: Cloudflare challenge page — use zenrows scrape for this site"
		: "0 candidates"),
);

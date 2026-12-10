const INITIATIVE = "";
const PERMS = 32;
const DATED =
	/\b20\d\d[-/.]\d\d?([-/.]\d\d?)?\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2},? 20\d\d\b/i;
const HISTORY = /\b(deprecated|superseded|addendum|amended|as of|previously|formerly|no longer)\b/gi;

function hash(s) {
	let h = 2166136261;
	for (let i = 0; i < s.length; i++) {
		h ^= s.charCodeAt(i);
		h = Math.imul(h, 16777619);
	}
	return h >>> 0;
}

function shingles(s) {
	const w = s.toLowerCase().replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter(Boolean);
	const out = new Set();
	for (let i = 0; i + 5 <= w.length; i += 2) out.add(hash(w.slice(i, i + 5).join(" ")));
	return out;
}

function mix(x, seed) {
	x = (x ^ seed) >>> 0;
	x = Math.imul(x ^ (x >>> 16), 0x85ebca6b) >>> 0;
	x = Math.imul(x ^ (x >>> 13), 0xc2b2ae35) >>> 0;
	return (x ^ (x >>> 16)) >>> 0;
}

function signature(sh) {
	const sig = [];
	for (let k = 0; k < PERMS; k++) {
		const seed = Math.imul(k + 1, 0x9e3779b1) >>> 0;
		let m = 0xffffffff;
		for (const h of sh) {
			const v = mix(h, seed);
			if (v < m) m = v;
		}
		sig.push(m.toString(16).padStart(8, "0"));
	}
	return sig.join("");
}

const listing = await get_spaces({});
const dbs = [
	...new Set(
		[
			...String(typeof listing === "string" ? listing : JSON.stringify(listing)).matchAll(
				/([A-Za-z][\w ]*\/Document)\b/g,
			),
		]
			.map((m) => m[1].trim()),
	),
];
log("databases " + JSON.stringify(dbs));

const want = INITIATIVE.toLowerCase();
let n = 0, chars = 0;
for (const db of dbs) {
	const sp = db.split("/")[0];
	const r = await query({
		query: {
			"q/from": db,
			"q/select": {
				Pub: ["fibery/public-id"],
				Name: [sp + "/Name"],
				Type: [sp + "/Doc Type", "enum/name"],
				Scope: [sp + "/Scope", "enum/name"],
				Src: [sp + "/Source Path"],
				Sec: [sp + "/Description", "Collaboration~Documents/secret"],
				Inits: { "q/from": sp + "/Initiatives", "q/select": { N: "Dev/Name" }, "q/limit": "q/no-limit" },
				Projs: { "q/from": sp + "/Projects", "q/select": { N: "Dev/Name" }, "q/limit": "q/no-limit" },
			},
			"q/limit": 1000,
		},
	});
	for (const d of r.result) {
		const inits = (d.Inits || []).map((x) => x.N);
		const projs = (d.Projs || []).map((x) => x.N);
		const src = d.Src || null;
		if (want) {
			const linked = [...inits, ...projs].some((x) => x.toLowerCase() === want);
			const mirrors = (src || "").toLowerCase().replace(/\\/g, "/").split("/").includes(want);
			if (!linked && !mirrors && d.Scope !== "Shared") continue;
		}
		const doc = await read_document({ secret: d.Sec });
		const text = (doc && doc.document) || "";
		n++;
		chars += text.length;
		log(
			"DOC " + JSON.stringify({
				db,
				pub: d.Pub,
				sec: d.Sec,
				name: d.Name,
				type: d.Type || null,
				scope: d.Scope || null,
				src,
				inits,
				projs,
				chars: text.length,
				tail: text.trim().slice(-60),
				datedName: DATED.test(d.Name || ""),
				history: (text.match(HISTORY) || []).length,
				sig: signature(shingles(text)),
			}),
		);
	}
}
log("SUMMARY " + JSON.stringify({ initiative: INITIATIVE || "all", docs: n, chars }));

// Shared by fetch-resumable.mjs and cups.mjs: the roster they both take, and how they stop on a wrong call.
import fs from "node:fs";

export const stop = (message) => {
	console.error(message);
	process.exit(2);
};

// PowerShell can put a byte order mark at the head of a JSON file, and JSON.parse refuses one.
export const readJson = (file) => JSON.parse(fs.readFileSync(file, "utf8").replace(/^\uFEFF/, ""));

/** The names of a roster file, an array of { name }, trimmed and in order. Repeats stay in. */
export function readRoster(file) {
	const rows = readJson(file);
	const names = Array.isArray(rows) ? rows.map((r) => (typeof r?.name === "string" ? r.name.trim() : "")) : [];
	if (!names.length) stop(`${file}: a roster is a JSON array of { "name": "..." } with at least one row`);
	const blank = names.findIndex((n) => !n);
	if (blank >= 0) stop(`${file}: row ${blank + 1} has no name`);
	return names;
}

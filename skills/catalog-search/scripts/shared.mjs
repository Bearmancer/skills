// Shared by fetch-resumable.mjs and cups.mjs: how they read a file of rows, and how they stop on a wrong call.
import fs from "node:fs";

export const stop = (message) => {
	console.error(message);
	process.exit(2);
};

/** The rows of a JSON array file. PowerShell can head one with a byte order mark, which JSON.parse refuses. */
export function readRows(file) {
	let rows;
	try {
		rows = JSON.parse(fs.readFileSync(file, "utf8").replace(/^\uFEFF/, ""));
	} catch (e) {
		stop(`${file}: ${e.message}`);
	}
	return Array.isArray(rows) ? rows : stop(`${file}: this is no JSON array`);
}

/** The names of a roster file, an array of { name }, trimmed and in order. Repeats stay in. */
export function readRoster(file) {
	const names = readRows(file).map((r) => (typeof r?.name === "string" ? r.name.trim() : ""));
	if (!names.length) stop(`${file}: a roster is a JSON array of { "name": "..." } with at least one row`);
	const blank = names.findIndex((n) => !n);
	if (blank >= 0) stop(`${file}: row ${blank + 1} has no name`);
	return names;
}

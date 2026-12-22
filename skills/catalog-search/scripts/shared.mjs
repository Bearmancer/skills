// Shared by fetch-resumable.mjs and cups.mjs: how they read a file of rows, and how they stop on a wrong call.
import fs from "node:fs";

export const stop = (message) => {
	console.error(message);
	process.exit(2);
};

/**
 * The rows of a JSON array file, as UTF-8 with or without a byte order mark. Windows PowerShell saves as ANSI unless
 * told otherwise, which would turn an accented name into another one, so any other encoding stops the run.
 */
export function readRows(file) {
	let rows;
	try {
		rows = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(fs.readFileSync(file)));
	} catch (e) {
		stop(`${file}: ${e.message}`);
	}
	return Array.isArray(rows) ? rows : stop(`${file}: this is no JSON array`);
}

/** The rows of a <site>.json that fetch-resumable.mjs wrote. A file in another shape is left alone. */
export function readSite(file) {
	const rows = readRows(file);
	if (rows.some((r) => !(r?.name && "ok" in r))) {
		stop(`${file}: a row lacks name or ok, so something else wrote it: use another folder`);
	}
	return rows;
}

/** The site answered for this row's name, with its page or by saying that it has none. A row without `page` is no answer. */
export const isAnswer = (row) => Boolean(row?.ok && row.page);

const plain = (url) =>
	decodeURIComponent(new URL(url).pathname).normalize("NFKD").replace(/[^\p{L}\p{N}]/gu, "").toLowerCase();
/** The page that answered carries another name than the one asked for: an alias of the same person, or somebody else. */
export const isMoved = (row) => Boolean(row?.found && plain(row.url) !== plain(row.page));

/** The names of a roster file, an array of { name }, trimmed and in order. Repeats stay in. */
export function readRoster(file) {
	const names = readRows(file).map((r) => (typeof r?.name === "string" ? r.name.trim() : ""));
	if (!names.length) stop(`${file}: a roster is a JSON array of { "name": "..." } with at least one row`);
	const blank = names.findIndex((n) => !n);
	if (blank >= 0) stop(`${file}: row ${blank + 1} has no name`);
	return names;
}

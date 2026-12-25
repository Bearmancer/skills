// The version of a folder of the Hub: a hash of the names and contents of its files, its keeper's included. A folder in
// it, such as the tests, is left out. The Hub says it of the folder it runs from, and the keeper reads it of the
// installed files and of each copy it makes of them.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const filesOf = (folder: string) =>
	readdirSync(folder, { withFileTypes: true }).filter((entry) => entry.isFile()).map((entry) => entry.name).sort();

export function versionOf(folder: string): string {
	const hash = new Bun.CryptoHasher("sha256");
	for (const name of filesOf(folder)) hash.update(name).update(readFileSync(join(folder, name)));
	return hash.digest("hex").slice(0, 12);
}

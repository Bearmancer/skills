// The shape of a reply on a plain route: the service's own body, with the Hub's lines in the field `hub`.
import { parsed } from "./json";

/** A body that the field can be added to. */
export function fields(text: string | undefined): object | undefined {
	const body: unknown = parsed(text);
	return typeof body === "object" && body !== null && !Array.isArray(body) ? body : undefined;
}

/** The body with the Hub's lines. One that is no object becomes the field `error`. */
export function withHub(text: string | undefined, lines: string[]): string {
	const own = fields(text) ?? (text ? { error: text } : {});
	return JSON.stringify({ ...own, ...(lines.length ? { hub: lines.join("\n") } : {}) });
}

// Reading JSON that comes from outside: a reply, a request, a file.
export function parsed(text: string | undefined): any {
	try {
		return JSON.parse(text ?? "");
	} catch {
		return undefined;
	}
}

/** The value at a dotted path, or undefined. */
export const valueAt = (data: unknown, path: string): unknown =>
	path.split(".").reduce<any>((value, part) => value?.[part], data);

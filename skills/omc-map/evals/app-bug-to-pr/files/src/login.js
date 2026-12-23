export function parseEmail(raw) {
	return raw.split("+")[0];
}

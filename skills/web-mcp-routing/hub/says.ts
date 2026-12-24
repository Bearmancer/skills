// What the Hub says. Other skills read these exact words, so they are part of its contract.
// Each line stands after the service's own text.
import type { Kind } from "./verdict";

const STATE: Record<Exclude<Kind, "invalid">, string> = { exhausted: "exhausted", low: "nearly empty" };

export const says = {
	invalid: (service: string, label: string) => `[Hub] ${service} key ${label} is invalid. Replace it.`,
	/** `next` is the label of the key now in use; none when no other key has more. */
	mayHaveRun: (service: string, label: string, kind: Exclude<Kind, "invalid">, next?: string) =>
		`[Hub] ${service} key ${label} is ${STATE[kind]}; ${next ? `now on ${next}` : "no other key has more"}. `
		+ "This call may already have run: repeat it only if that is safe.",
	keysFault: (service: string, file: string) => `[Hub] ${service} is stopped: cannot read ${file}.`,
	noUsableKey: (service: string, keys: { label: string; kind: Kind; until: number }[]) => {
		const each = keys.map(({ label, kind, until }) =>
			kind === "invalid"
				? `${label} invalid`
				: `${label} ${STATE[kind]}, tried again ${new Date(until).toISOString()}`
		);
		return `[Hub] no usable ${service} key: ${each.join("; ")}.`;
	},
};

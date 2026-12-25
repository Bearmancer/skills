// What the Hub and its keeper say. The exact words are a contract.
// A line of the Hub stands after the service's own text; the keeper's are its notifications.
import { config } from "./settings";
import type { Doubt, Kind, Shortage } from "./verdict";

const reasons: Record<Doubt, string> = {
	limit: "a limit is reached although credit shows",
	hidden: "no credit shows and a balance read is hidden",
};

export const says = {
	invalid: (service: string, label: string) => `[Hub] ${service} key ${label} is invalid. Replace it.`,
	/** `next` is the label of the key now in use; none when no other key has more. */
	mayHaveRun: (service: string, label: string, kind: Shortage, next?: string) =>
		`[Hub] ${service} key ${label} is ${kind}; ${next ? `now on ${next}` : "no other key has more"}. `
		+ "This call may already have run: repeat it only if that is safe.",
	/** `next` is the label of the key now in use; none when there is no other to move to. */
	inDoubt: (service: string, label: string, doubt: Doubt, next?: string) =>
		`[Hub] ${service} key ${label} is in doubt: ${reasons[doubt]}. ${
			next ? `Now on ${next}` : "No other key has more"
		}. `
		+ "Retry once if that is safe.",
	/** `label` is the key the browser tools last ran on. */
	browserEnded: (service: string, label: string) =>
		`[Hub] the ${service} browser session ended with key ${label}. Open a new one.`,
	/** `state` is why the key cannot serve it. */
	jobKey: (service: string, label: string, state: string) =>
		`[Hub] this ${service} job belongs to key ${label}, which is ${state}.`,
	unlisted: (service: string) => `[Hub] ${service} tools cannot be listed: no key could be checked.`,
	keysFault: (service: string, file: string) => `[Hub] ${service} is stopped: cannot read ${file}.`,
	noUsableKey: (service: string, keys: { label: string; kind: Kind; until: number }[]) => {
		const each = keys.map(({ label, kind, until }) =>
			kind === "invalid"
				? `${label} invalid`
				: `${label} ${kind}, tried again ${new Date(until).toISOString()}`
		);
		// Every key that was tried may have left the file, or be unmarked, before the next one could be.
		return `[Hub] no usable ${service} key: ${each.join("; ") || "none is left to try"}.`;
	},
	keepsCrashing: (times: number, logFile: string) =>
		`The Hub keeps crashing: ${times} times within ten minutes. See ${logFile}.`,
	portHeld: (port: number, program: string | undefined, pid: number) =>
		`Port ${port} is held by another program: ${program ?? "one that cannot be named"} (process ${pid}). `
		+ "The Hub cannot start until that program lets it go.",
	updateUncopied: (version: string, logFile: string) =>
		`The Hub's update ${version} cannot be copied, and is tried again at each check. See ${logFile}.`,
	updateSilent: (version: string, logFile: string) =>
		`The Hub's update ${version} did not answer within ${config.answerMs / 1000} seconds and is not used. `
		+ `The last good version stays. See ${logFile}.`,
	updateCrashed: (version: string, logFile: string, instead?: string) =>
		`The Hub's update ${version} crashed three times before it had run for ten minutes and was undone. `
		+ (instead
			? `The copy of the last good version is damaged: version ${instead} runs.`
			: "The last good version is back.")
		+ ` See ${logFile}.`,
	otherVersion: (damaged: string, instead: string, logFile: string) =>
		`The copy of the Hub's version ${damaged} is damaged: version ${instead} runs instead. See ${logFile}.`,
	keeperFailed: (version: string, logFile: string) =>
		`The keeper in the Hub's update ${version} failed. The old keeper stays in charge. See ${logFile}.`,
	keeperFellBack: (version: string, logFile: string) =>
		`The keeper in the Hub's update ${version} no longer works. The one before it checks in its place. See ${logFile}.`,
	keeperAllFailed: (logFile: string) =>
		`Every saved copy of the Hub's keeper has failed. The installed one is doing the checks. See ${logFile}.`,
	checkFails: (why: string, logFile: string) => `The check of the Hub keeps failing: ${why}. See ${logFile}.`,
	unsaved: (logFile: string) =>
		`The Hub's keeper cannot write its state, so a frozen Hub would not be replaced. See ${logFile}.`,
	unstoppable: (pid: number) =>
		`The Hub (process ${pid}) cannot be stopped: Windows refuses it, as for one started from an administrator `
		+ "terminal. End it by hand: the keeper then starts a new one.",
	frozenUnproven: (pid: number) =>
		`The Hub (process ${pid}) is frozen, and it cannot be proven that the keeper started it. `
		+ "End it by hand: the keeper then starts a new one.",
};

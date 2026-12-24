// The Hub's lines, in the spec's words.
export const invalid = (service: string, label = "L1") => `[Hub] ${service} key ${label} is invalid. Replace it.`;
export const mayHaveRun = (service: string, kind: "exhausted" | "nearly empty", next = "now on L2") =>
	`[Hub] ${service} key L1 is ${kind}; ${next}. This call may already have run: repeat it only if that is safe.`;
export const inDoubt = (service: string, reason: string, next = "Now on L2") =>
	`[Hub] ${service} key L1 is in doubt: ${reason}. ${next}. Retry once if that is safe.`;
export const LIMIT = "a limit is reached although credit shows";
export const HIDDEN = "no credit shows and a balance read is hidden";
export const unlisted = (service: string) => `[Hub] ${service} tools cannot be listed: no key could be checked.`;
/** The no usable key line, its times replaced by T. */
export const noUsable = (service: string, ...keys: string[]) => `[Hub] no usable ${service} key: ${keys.join("; ")}.`;
export const timeless = (text: string) => text.replace(/\d{4}-\d\d-\d\dT[\d:.]+Z/g, "T");

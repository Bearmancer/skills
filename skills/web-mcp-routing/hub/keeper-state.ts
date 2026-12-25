// What the keeper keeps from one check for the next, in keeper.json, and the notifications, which are noted there.
import { readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { folder, log } from "./log";
import { notify } from "./notify";

/** The Hub on record, which the keeper started or has taken on record: `at` when, by the keeper's clock, and `started`
 *  its start time as Windows knows the process. */
export type HubRecord = { pid: number; at: number; started?: string };

/** What one check keeps for the next. */
export type State = {
	/** No other process is ever stopped. */
	hub?: HubRecord;
	/** When a check last got no answer from it. */
	missedAt?: number;
	/** The other program on the port that the owner has been told of. */
	named?: string;
	/** The process of which the owner has been told, once, that the keeper can do nothing about it. */
	toldOf?: number;
	/** When the Hub ended by itself or was replaced; what is older than ten minutes is dropped at the next time. */
	crashes?: number[];
	/** When the owner was last told that it keeps crashing. */
	crashNoticeAt?: number;
	/** The keys files at fault at the last check, and whether the owner has been told of each. */
	faults?: Record<string, "seen" | "told">;
	/** The last line logged about the port or an unprovable Hub, and the last failure: each is written once, also while
	 *  the notification about it cannot be shown. */
	logged?: string;
	failed?: string;
	/** The version of the copy the Hub is run from. */
	runs?: string;
	/** Installed files that differ from that copy, as a check saw them, and when it did. */
	seen?: string;
	seenAt?: number;
	/** A version whose Hub has answered on trial and waits until no call runs. */
	ready?: string;
	/** Since a swap, until the new Hub has proven itself (update.ts): when it was, the last good version, how often the
	 *  new Hub has ended, how many checks it has answered, and when the last of them was counted. */
	fresh?: { since: number; good: string; ends: number; checks: number; at: number };
	/** Versions whose Hub did not answer or kept ending, which are not tried again. */
	rejected?: string[];
	/** The version whose keeper has failed once when it was to take over, and the one whose keeper failed again, which
	 *  is not tried again. */
	triedKeeper?: string;
	failedKeeper?: string;
	/** The version whose keeper, once in charge, failed: what is logged of it, and what the owner has been told. */
	fellBack?: string;
	toldFellBack?: string;
	/** What the owner is still to be told about an update. */
	news?: string;
};

/** Whether what a file holds is a state: a damaged one must not stop every check after it. */
function isState(saved: unknown): saved is State {
	const record = (value: unknown): value is Record<string, unknown> =>
		typeof value === "object" && value !== null && !Array.isArray(value);
	const absentOr = (value: unknown, fits: (value: unknown) => boolean) => value === undefined || fits(value);
	const number = (value: unknown) => typeof value === "number";
	const text = (value: unknown) => typeof value === "string";
	if (!record(saved)) return false;
	const { hub, missedAt, seenAt, named, toldOf, crashes, crashNoticeAt, faults, logged, failed } = saved;
	const { runs, seen, ready, fresh, rejected, triedKeeper, failedKeeper, fellBack, toldFellBack, news } = saved;
	// The process number goes into a command, and that process may be stopped.
	const hubFits = (value: unknown) =>
		record(value) && Number.isInteger(value.pid) && number(value.at) && absentOr(value.started, text);
	const freshFits = (value: unknown) =>
		record(value) && text(value.good) && [value.since, value.ends, value.checks, value.at].every(number);
	return absentOr(hub, hubFits)
		&& [missedAt, seenAt, toldOf, crashNoticeAt].every((value) => absentOr(value, number))
		&& [named, logged, failed, runs, seen, ready, news].every((value) => absentOr(value, text))
		&& [triedKeeper, failedKeeper, fellBack, toldFellBack].every((value) => absentOr(value, text))
		&& absentOr(crashes, (value) => Array.isArray(value) && value.every(number))
		&& absentOr(fresh, freshFits)
		&& absentOr(rejected, (value) => Array.isArray(value) && value.every(text))
		&& absentOr(
			faults,
			(value) => record(value) && Object.values(value).every((v) => v === "seen" || v === "told"),
		);
}

const stateFile = join(folder, "keeper.json");
export let state: State = load();
function load(): State {
	try {
		const saved = JSON.parse(readFileSync(stateFile, "utf8"));
		if (isState(saved)) return saved;
		throw new Error("not a state");
	} catch (error) {
		if ((error as { code?: string }).code !== "ENOENT") log("keeper: its state could not be read, started over");
		return {};
	}
}

/** Read the file again, after another keeper has written it. */
export function reload() {
	state = load();
}

let unsaved = false;
/** A state that cannot be written, as on a full disk, must not keep the Hub down: the check goes on, so a missing Hub
 *  is still started. What needs the check before it, as replacing a frozen Hub does, waits until the state can be
 *  written again. False when it was not written. */
export function save(): boolean {
	try {
		writeFileSync(`${stateFile}.tmp`, JSON.stringify(state));
		renameSync(`${stateFile}.tmp`, stateFile);
		return true;
	} catch (error) {
		if (!unsaved) log(`keeper: cannot write its state: ${(error as Error).message}`);
		unsaved = true;
		return false;
	}
}

/** Why a notification of this check could not be shown, when one could not. */
export let untold: Error | undefined;

/** Shows a notification, and only then notes the owner as told. What cannot be noted would show again at every check,
 *  so it waits until the state can be written. It shows again only if writing fails right after it was shown. One that
 *  cannot be shown does not end the check. */
export async function tell(notice: string, note: () => void) {
	if (!save()) return;
	try {
		await notify(notice);
	} catch (error) {
		untold = error as Error;
		return;
	}
	note();
	save();
}

/** Two things seen at two checks count as two only this far apart: a keeper that takes over a check from another that
 *  failed runs seconds after it. */
export const APART_MS = 30_000;

/** Whether `at` lies less than `span` before now. A time after now, from before the clock was set back, does not. */
export const within = (at: number | undefined, span: number, now: number) =>
	at !== undefined && at <= now && now - at < span;

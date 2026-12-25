// "Check now", which the owner asks for: read every key's balance, correct the marks and show how each key stands. No
// key is quoted, only its label and fingerprint.
import { readBalance } from "./balance";
import { usable } from "./choose";
import { type Key, KeysFault, readKeys } from "./keys";
import { log } from "./log";
import { correct, mark, markOf, unmark } from "./marks";
import { credential, type Service } from "./settings";
import { decide, standing } from "./verdict";

/** For a service that shows no balance: one tiny request to its API says how a key stands. Returns the HTTP status, or
 *  nothing when no reply came, which proves nothing. */
async function probe(service: Service, key: Key): Promise<number | undefined> {
	const { path, body } = service.probe!;
	try {
		const r = await fetch(service.api + path, {
			method: "POST",
			headers: [credential(service, key.key), ["content-type", "application/json"]],
			body: JSON.stringify(body),
			redirect: "manual",
			signal: AbortSignal.timeout(30_000),
		});
		const text = await r.text();
		if (r.ok) unmark(service, key);
		else {
			const reply = { status: r.status, error: true, judged: true, blocks: [text] };
			const kind = (await decide(service, reply, async () => []))?.kind;
			if (kind === "invalid" || kind === "exhausted") mark(service, key, { kind });
		}
		return r.status;
	} catch (error) {
		const why = (error as { code?: string }).code ?? (error as Error).name;
		log(`${service.name} key ${key.label}: not checked: ${why}`);
		return undefined;
	}
}

async function stateOf(service: Service, key: Key) {
	const reads = await readBalance(service, key, true);
	correct(service, key, standing(reads));
	const probeStatus = service.probe ? await probe(service, key) : undefined;
	const found = markOf(key);
	return {
		label: key.label,
		fingerprint: key.fingerprint,
		mark: found ? { kind: found.kind, until: new Date(found.until).toISOString() } : null,
		balance: reads.map((read) => (read.state === "shown" ? { state: read.state, left: read.left } : read)),
		probeStatus,
	};
}

/** One service's keys, and the label of the one new calls go to; or the keys file at fault. */
async function checkService(service: Service) {
	try {
		const keys = await readKeys(service);
		const states = await Promise.all(keys.map((key) => stateOf(service, key)));
		return { inUse: usable(service, keys)[0]?.label, keys: states };
	} catch (error) {
		if (error instanceof KeysFault) return { fault: error.file };
		throw error;
	}
}

export async function checkNow(services: Service[]) {
	const checked = services.map(async (service) => [service.name, await checkService(service)] as const);
	return Object.fromEntries(await Promise.all(checked));
}

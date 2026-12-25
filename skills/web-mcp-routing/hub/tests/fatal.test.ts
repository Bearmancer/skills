// A Hub that dies of an error says why in its log: the keeper starts it with its error output ignored.
import { expect, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { HUB, sandbox, throwawayHome } from "./harness";
import { unusedPort } from "./keeper-harness";

/** Runs a script to its end as a Hub in a throwaway home, and returns what the log and the error output hold. */
async function diesWith(home: string, script: string, port: number) {
	const hub = Bun.spawn([process.execPath, script], {
		env: sandbox(home, { HUB_HOME: home, HUB_PORT: String(port) }),
		stdout: "ignore",
		stderr: "pipe",
	});
	const stderr = await new Response(hub.stderr).text();
	expect(await hub.exited).toBe(1);
	return { log: readFileSync(join(home, ".rigor", "hub", "hub.log"), "utf8"), stderr };
}

test("a Hub that cannot listen logs the error's name, its code and its place", async () => {
	const port = unusedPort();
	const other = Bun.serve({ hostname: "127.0.0.1", port, fetch: () => new Response() });

	const { log, stderr } = await diesWith(throwawayHome(), HUB, port).finally(() => other.stop(true));

	expect(log).toContain("the Hub ended on an error: Error EADDRINUSE");
	expect(log).toMatch(/hub\.ts:\d+:\d+/);
	expect(log).not.toContain("Is port");
	// Whoever starts the Hub by hand sees it too.
	expect(stderr).toContain("the Hub ended on an error: Error EADDRINUSE");
	expect(stderr).not.toContain("Is port");
});

for (
	const [what, fail, name] of [
		[
			"a thrown error",
			`throw Object.assign(new TypeError("quotes\\nat tvly-made-up-key"), { code: "E_X" })`,
			"TypeError E_X",
		],
		["a rejected text", `void Promise.reject("tvly-made-up-key")`, "string"],
	] as const
) {
	test(`${what} that ends the Hub is logged without its message`, async () => {
		const home = throwawayHome();
		const script = join(home, "failing.ts");
		writeFileSync(
			script,
			`import ${JSON.stringify(pathToFileURL(HUB).href)};\nsetTimeout(() => { ${fail}; }, 20);\n`,
		);

		const { log, stderr } = await diesWith(home, script, unusedPort());

		expect(log).toContain(`the Hub ended on an error: ${name}`);
		expect(log + stderr).not.toContain("made-up");
	});
}

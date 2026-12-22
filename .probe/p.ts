import { $ } from "bun";
import { mkdirSync, writeFileSync } from "fs";
const t = async (n: string, f: () => any) => {
	console.log("--- bun", n);
	try {
		const r = await f();
		console.log(r);
	} catch (e: any) {
		console.log("ERR", e?.exitCode, String(e?.stderr ?? ""), String(e?.message ?? e));
	}
};
process.chdir(process.env.RUNNER_TEMP ?? "/tmp");
writeFileSync("argv.py", "import sys\nprint(len(sys.argv)-1, sys.argv[1:])\n");
const py = process.platform === "win32" ? "python" : "python3";
await t("version", () => Bun.version + " cwd " + process.cwd());
await t("array", async () => {
	const a = ["x y", "z"];
	return (await $`${py} argv.py ${a}`.text());
});
await t("literal backslash", async () => (await $`${py} argv.py C:\Users\me\x`.text()));
await t("interpolated backslash", async () => {
	const p = "C:\\Users\\me\\x";
	return (await $`${py} argv.py ${p}`.text());
});
await t("quoted literal backslash", async () => (await $`${py} argv.py "C:\Users\me\x"`.text()));
await t("sq literal backslash", async () => (await $`${py} argv.py 'C:\Users\me\x'`.text()));
await t("amp", async () => (await $`${py} argv.py a?b=1&c=2`.text()));
await t("question glob", async () => (await $`${py} argv.py a?b=1`.text()));
await t("star noglob", async () => (await $`${py} argv.py nope*.zzz`.text()));
await t("quoted amp", async () => (await $`${py} argv.py "a?b=1&c=2"`.text()));
await t("raw interp", async () => {
	const c = "argv.py q r";
	return (await $`${py} ${c}`.nothrow().text()) + (await $`${py} ${{ raw: c }}`.text());
});
await t("nonzero throws", async () => (await $`${py} -c "import sys;sys.exit(3)"`));
await t("cwd()", async () => {
	mkdirSync("sub", { recursive: true });
	return (await $`pwd`.cwd("sub").text());
});
await t("spawn timeout", async () => {
	const p = Bun.spawn([py, "-c", "import time;time.sleep(30)"], { timeout: 1500 });
	const s = Date.now();
	await p.exited;
	return [p.exitCode, p.signalCode, Date.now() - s];
});
await t("replace $`", () => "AAA X BBB".replace("X", "Bun.$`cmd`"));
await t("replace fn", () => "AAA X BBB".replace("X", () => "Bun.$`cmd`"));

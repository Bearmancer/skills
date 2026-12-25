// What ends the Hub goes to its log first: the keeper starts it with its error output ignored. The Hub imports this
// before its other modules, so that what one of them throws as it loads is caught too. Two things still end the Hub
// without a line: a module that cannot be read at all, as with a syntax error, and a fault in what the log itself
// needs, settings.ts and its settings file.
import { log } from "./log";

/** The name, the code and the places in files that the stack names, never the message: it can quote a key. */
function die(error: unknown) {
	const { name, code, stack = "" } = error instanceof Error ? (error as Error & { code?: string }) : {};
	const places = stack.match(/^\s+at (?:.*\()?(?:[A-Za-z]:\\|\/).*:\d+:\d+\)?$/gm) ?? [];
	const line = [`the Hub ended on an error: ${[name ?? typeof error, code].filter(Boolean).join(" ")}`, ...places]
		.join("\n");
	console.error(line); // for whoever started it by hand: this takes the place of what Bun would have printed
	log(line);
	process.exit(1);
}

process.on("uncaughtException", die);
process.on("unhandledRejection", die);

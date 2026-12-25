// What ends the Hub goes to its log first: the keeper starts it with its error output ignored. The Hub imports this
// before its other modules, so that an error while they load is caught too.
import { log } from "./log";

/** The name, the code and the places in files that the stack names, never the message: it can quote a key. */
function die(error: unknown) {
	const { name, code, stack = "" } = error instanceof Error ? (error as Error & { code?: string }) : {};
	const places = stack.match(/^\s+at (?:.*\()?(?:[A-Za-z]:\\|\/).*:\d+:\d+\)?$/gm) ?? [];
	log([`the Hub ended on an error: ${[name ?? typeof error, code].filter(Boolean).join(" ")}`, ...places].join("\n"));
	process.exit(1);
}

process.on("uncaughtException", die);
process.on("unhandledRejection", die);

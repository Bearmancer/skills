# Browser reproduction and QA

A browser UI bug needs a rendered browser, not curl: browsers carry cookies, storage, service workers, client JavaScript and viewport-dependent CSS that an HTTP client does not. Pick the engine by what the bug needs.

| The bug needs                                                                | Use                                                                                                                                                 |
| ---------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| A public page, a fresh profile, a pinned viewport, traces or network capture | A Playwright script with a throwaway profile: the repeatable loop and the regression test                                                           |
| The user's login, cookies or open tabs                                       | The user's real browser through the session's browser tools (the `browse` MCP server, or the `chrome-browser` skill); never a copy of their profile |

Use an installed browser; if none is installed, report that rather than downloading one silently.

## Reproduce with a trace

```ts
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright";

const profile = mkdtempSync(join(tmpdir(), "debug-repro-"));
const context = await chromium.launchPersistentContext(profile, { headless: true });
await context.tracing.start({ screenshots: true, snapshots: true });
const page = await context.newPage();
const consoleErrors: string[] = [];
page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
try {
	await page.goto(url);
	const submitted = page.waitForResponse(/\/api\/submit/);
	await page.getByLabel("Email").fill(value);
	await page.getByRole("button", { name: "Submit" }).click();
	const res = await submitted;
	console.log(res.status(), (await res.text()).slice(0, 500));
	await page.getByRole("status").filter({ hasText: "Saved" }).waitFor({ timeout: 10_000 });
} finally {
	await context.tracing.stop({ path: join(traceDir, "trace.zip") });
	await context.close();
	rmSync(profile, { recursive: true, force: true });
}
```

A screenshot alone is not an assertion. Assert the exact observable state (a role, an accessible name, a value) and fail when it is absent.

## Read the network instead of guessing

Subscribe to the response **before** triggering the action (`page.waitForResponse(...)` created ahead of the click), then await that specific response. Do not sleep, and do not wait for generic network idleness. To test an error path, fail one request on purpose with `page.route(pattern, (r) => r.fulfill({ status: 500 }))`.

## The user's own browser

When the bug happens only signed in, the value of the real browser is its state. Never read credentials through page evaluation, never clear the profile's data, and close the tabs you opened.

## Viewport and device

Emulate the device the bug was seen on (Playwright's `devices["iPhone 14"]` sets viewport, scale, user agent and touch together), matching the pixel scale as well as the size.

## Headless versus headed

Run headed (with a display) when the behaviour may differ headed. State which mode produced the evidence; a headless capture does not prove desktop permissions or window behaviour.

## Gotchas

- Wait for state, not time: a locator, `waitForURL`, or an awaited response is the signal.
- Element handles go stale after navigation or a large DOM change; re-query.
- A fresh profile per run stops cached state leaking between runs.
- Give each run its own output directory and a bounded lifetime.

## Cleanup

Close the context or session even on failure, stop the fixture server, and remove only this run's profile directory. Keep requested screenshots and traces; traces that hold auth data stay private and out of the repo.

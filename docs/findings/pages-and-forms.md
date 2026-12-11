# Page, form and render lessons

Archived verbatim from Fibery Findings (Dev/Issue Kind Finding) on 2026-12-11, then removed from Fibery. One section per lesson, ordered by Fibery issue number; "Issue N" is the former Fibery public id.

## probe read the next-open card at -610 px plus a blank screenshot, looked like a layout bug

Issue 523 · Shared · OpenCode · verified 2026-12-03

measurement taken mid smooth-scroll on a 19,000 px page. Rule: sample scroll position across \~2 s before declaring a scroll bug; re-shoot blank screenshots after settle. recorded.

## form page stuck on Loading..., zero tabs, theme button empty

Issue 540 · Shared · OpenCode · verified 2026-12-03

top-level const top collides with window.top; the classic script fails to parse (decision-form/assets/form.html before ef6cc9a). Rule: never use top/name/status/parent/length as identifiers in page scripts; read the console first on a blank page. shipped: renamed to hub in ef6cc9a.

## decision-form GET http://localhost:8765/ returned 404

Issue 560 · Shared · OpenCode · verified 2026-12-03

form.py accepts only Host 127.0.0.1:<port> and the tailnet name. Rule: probe with 127.0.0.1. recorded.

## unsent draft saved by the old form page silently dropped after the draft-format upgrade

Issue 580 · Shared · OpenCode · verified 2026-12-03

new loader only restores drafts carrying a base version. Rule: detect the legacy draft shape (no sigs key) and migrate on load; probe both draft shapes after any storage-format change. fixed.

## eval failed: A confirm dialog is open: "Clear every note and choice on this page?"

Issue 596 · Shared · OpenCode · verified 2026-12-03

test page triggered confirm. Rule: handle dialogs explicitly with the dialog tool. fixed.

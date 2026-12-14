# First-Run Trigger and Verification

A first-run tour fails silently: when it does not start, the visitor sees an ordinary page and nothing reports an error. Treat the automatic start as a feature with its own code path, its own persistence contract and its own test.

## Why it breaks unnoticed

- **A rewrite drops the trigger.** The manual "Help" replay keeps working, so a smoke test that clicks Help passes while the automatic start is gone.
- **The developer's browser masks the regression.** The "tour seen" flag, or state from an older build, persists in the developer's profile. The tour "works here" and "fails on the phone and in another browser" because those profiles are clean, not because of the engine.
- **Changing the user agent is not a different browser.** Spoofing the user agent keeps the same engine, storage and cache. Reproduce with a fresh profile or browser context in each engine family: Chromium (Chrome, Edge, Brave), Gecko (Firefox) and WebKit (Safari, every iOS browser).

## Trigger contract

1. Read the persisted flag behind one helper that returns "offer the tour" only when storage is readable and the flag is absent.
2. If storage throws (private modes, blocked site data, sandboxed frames), do not start automatically. Otherwise the tour reappears on every visit. Keep the manual replay available.
3. Start after the initial route and its content have rendered, so step targets exist. Wait for the route promise, then a short settle delay.
4. Check the flag again inside the delayed callback, and skip the start when another tour is active or a modal dialog is open.
5. Set the flag on the first start or on completion and skip, as a deliberate product choice. Never set it only on completion if an abandoned tab should not replay the tour forever.
6. When the tour engine is lazy-loaded, bound the load with a timeout and a fallback. The fallback must follow the same storage rule: an automatic fallback dialog must not open when the flag cannot be persisted.

## Verification

- Use a clean browser context for each run, on a phone viewport with touch enabled (for example 390×844) and on a desktop viewport.
- Assert that the popover becomes visible without user action, that every step's popover lies inside the viewport, that the flag is written, and that a reload does not start the tour again.
- Add a case where storage access throws. Assert that no tour and no fallback dialog opens.
- Run the same check in all three engine families. Record any engine that could not run, and do not claim cross-engine coverage from one engine.
- Make every other UI test seed the "seen" flag before page scripts run. Otherwise the automatic overlay intercepts their clicks and their failures point at the wrong cause.

## Shipping the fix

If a CDN or long-lived browser cache serves the site, bump the asset version in the script and stylesheet URLs, and propagate the version to dynamically imported modules. Then confirm on the deployed page that it serves the new revision. See [published assets](../../../../engineering/practices/ui-design-craftsmanship/references/rendered-interface-verification.md#verify-published-assets).

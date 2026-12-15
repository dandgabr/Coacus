---
name: chrome-extensions
description: >
  Guides building and publishing Chrome browser extensions using Manifest V3 best practices
  and Chrome Web Store compliance workflows. Activates when creating, debugging, migrating,
  or publishing Chrome extensions, Manifest V3 manifests, extension service workers, content
  scripts, popups, side panels, offscreen documents, DevTools panels, declarativeNetRequest
  rules, chrome.userScripts, chrome.identity OAuth, or CHROMEWEBSTORE.md store listings,
  permission justifications, and privacy disclosures.
---

<!-- Adapted from GoogleChrome/modern-web-guidance-src (Apache-2.0), Copyright Google LLC; modified for Coacus -->

# Chrome Extensions (Manifest V3 & Chrome Web Store)

> **Sibling Disambiguation — Load the Right Skill:**
> - **Web page UI primitives (CSS Anchor Positioning, popovers, forms, Web Components)** → `modern-web-platform-ui`
> - **Web page Core Web Vitals and main-thread scheduling** → `web-performance-cwv`
> - **Web application security headers (CSP, Trusted Types, COOP/COEP)** → `browser-platform-security`
> - **This skill (`chrome-extensions`)** → Chrome Extension Manifest V3 architecture, `chrome.*` APIs, extension lifecycle/security pitfalls, and Chrome Web Store publishing.

> **Version & Support Anchor (`resolved 2026-12-15`):** Grounded in Chrome for Developers Extensions documentation (`https://developer.chrome.com/docs/extensions/reference/`), Manifest V3 migration guide (`https://developer.chrome.com/docs/extensions/develop/migrate`), and Chrome Web Store Program Policies (`https://developer.chrome.com/docs/webstore/program-policies/`).

---

## 1. Manifest V3 Baseline

Never generate Manifest V2 code:
- `background.service_worker` (not `background.scripts`)
- `chrome.action` (not `chrome.browserAction`)
- `chrome.scripting.executeScript` (not `chrome.tabs.executeScript`)
- `host_permissions` separated from `permissions`
- External `<script src="...">` and `addEventListener()` only — never inline `<script>` or inline `onclick=` handlers

---

## 2. High-Signal MV3 Course-Correction Rules

Violating these rules produces broken or silently failing extensions:

### Lifecycle, State, and Messaging
1. **Service workers are ephemeral (~30 s idle timeout)**: never store state in global variables and never use `setTimeout`/`setInterval`. Persist state in `chrome.storage.local`/`chrome.storage.session`, schedule work with `chrome.alarms`, and register all event listeners synchronously at the top level.
2. **Async `onMessage` requires `return true`** (or returning a Promise in Chrome 99+, `resolved 2026-12-15`, `https://developer.chrome.com/docs/extensions/develop/concepts/messaging`): never mix `return true` + `sendResponse` with a returned Promise. Prefer `async`/`await` over nested `.then()` chains.
3. **Content scripts must not block the main thread**: batch heavy DOM mutations with `requestAnimationFrame` and `scheduler.yield()`, and traverse text with `TreeWalker` instead of regex on `innerHTML`.
4. **`chrome.windows` has NO `.query()` method**: use `getAll`, `getLastFocused`, `getCurrent`, or `get(windowId)` with `{ populate: true }`.

### UI Surfaces, Offscreen, and Media Capture
5. **Icons and notification images must exist**: every file path referenced in `icons`, `default_icon`, `chrome.notifications.create()`, or `chrome.action.setIcon()` must be a real image at the declared pixel dimensions — otherwise omit `icons` from the manifest (or generate a runtime data URL via `OffscreenCanvas`).
6. **`chrome.action` requires `"action": {}` in `manifest.json`**: without it, `chrome.action` is `undefined`.
7. **Side panel requires an explicit open trigger**: declaring `"side_panel": { "default_path": "..." }` alone does not open it. Use `chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true })` (note: `openPanelOnActionClick`, **NOT** `openPanelOnActionIconClick`, which throws a synchronous TypeError!) or `chrome.action.onClicked` — and do **not** also define `default_popup`.
8. **DevTools panel URLs are relative to the extension root**, not relative to `devtools/devtools.js` (e.g., pass `"devtools/panel/panel.html"`, not `"panel/panel.html"`).
9. **Offscreen documents lack most `chrome.*` APIs**: only `chrome.runtime` messaging, `chrome.runtime.getURL`, and standard Web APIs (`MediaRecorder`, Canvas, Web Audio, `fetch`) work there. Bridge `chrome.downloads`, `chrome.action`, and notifications back to the service worker via `chrome.runtime.sendMessage`.
10. **Lock exclusive media/offscreen resources with a state machine** (`idle` → `starting` → `recording` → `stopping` → `idle`) in `chrome.storage.session` to prevent `"Cannot capture a tab with an active stream"` or duplicate `chrome.offscreen.createDocument()` errors.
11. **`chrome.desktopCapture.chooseDesktopMedia()` from a service worker** requires passing the active `tab` as `targetTab` AND declaring `"tabs"` permission so `tab.url` is populated. Prefer `chrome.tabCapture.getMediaStreamId()` for tab-only recording.
12. **Context menus**: confirm actions visually (notification, badge flash, or toast). Note: `"tab"` context in `chrome.contextMenus` requires Chrome 150+ (`resolved 2026-12-15`, `https://developer.chrome.com/docs/extensions/reference/api/contextMenus`).
13. **Prompt API (`LanguageModel`)**: works in service worker, popup, and side panel without extra manifest permissions (Chrome 138+, `resolved 2026-12-15`, `https://developer.chrome.com/docs/ai/prompt-api`), and exposes extension-only `LanguageModel.params()`. Remove deprecated `self.ai.languageModel` and `aiLanguageModelOriginTrial`.

### Permissions, CSP, Identity, and User Scripts
14. **`tab.url` and `tab.title` require `"tabs"` permission**: without it, they silently return `undefined`.
15. **`activeTab` does NOT work from side panels or popup buttons**: `activeTab` only activates on direct browser gestures (action icon click, context menu, keyboard command, omnibox). Side panels reading/scripting tabs need `tabs` + scoped `host_permissions`.
16. **`chrome.permissions.request()` gesture window**: a UI user gesture survives one `chrome.runtime.sendMessage` hop into the service worker, but **only synchronously** — call `chrome.permissions.request()` BEFORE any `await` in the `onMessage` listener.
17. **Arbitrary code execution requires sandboxing**: extension CSP permanently blocks `eval()`, `new Function()`, and inline scripts. Use a manifest `"sandbox": { "pages": ["sandbox.html"] }` iframe with `postMessage` (never `iframe.contentDocument`), a Blob URL, or `srcdoc`.
18. **`chrome.userScripts` pitfalls** (`resolved 2026-12-15`, `https://developer.chrome.com/docs/extensions/reference/api/userScripts`):
    - Accessing `chrome.userScripts` throws unless the user opted in (**"Allow User Scripts"** toggle on extension details in Chrome 138+, or Developer mode in Chrome < 138). Always guard with a `try { chrome.userScripts; } catch` check.
    - Registered scripts are **cleared on extension update** — persist configs in `chrome.storage.local` and re-register in `runtime.onInstalled` (`reason === 'update'`).
    - Messaging requires `configureWorld({ messaging: true })` and listening on `chrome.runtime.onUserScriptMessage` (not `onMessage`).
    - Each `js` entry must specify **exactly one** of `code` or `file`; script `id` cannot start with `_`.
19. **`chrome.identity` extension ID stability**: unpacked dev IDs change when folders move and differ from the Chrome Web Store ID. Pin a `"key"` in dev `manifest.json` and update the OAuth client with the store-assigned ID after publishing.

---

## 3. Chrome Web Store Publishing (`CHROMEWEBSTORE.md`)

Maintain a root `CHROMEWEBSTORE.md` as the single source of truth for store listing copy, permissions justifications, data-use disclosures, privacy policy URL, and version history — and exclude `CHROMEWEBSTORE.md`, `.git/`, `node_modules/`, and `.env` from the submission ZIP.

- **Strip implementation details from store copy**: write user benefits ("Automatically detects new content as you browse", "Blocks trackers without reading your page"), never API or framework names (`MutationObserver`, `Shadow DOM`, `declarativeNetRequest`, `chrome.storage.sync`).
- **Justify every permission and `host_permission` specifically**: `"Required for functionality"` is rejected. Disclose `chrome.storage.sync` as off-device transmission to Google servers and keep the privacy policy URL live and consistent with the disclosure form.

---

## 4. Deep References

Read the matching reference before writing extension code or store assets:

- [references/mv3-service-worker-and-messaging.md](references/mv3-service-worker-and-messaging.md) — Service worker lifecycle, `chrome.storage` tiers, `chrome.alarms`, message passing & ports, content scripts, tabs/windows/groups, external APIs, `declarativeNetRequest`, and Prompt API wiring.
- [references/ui-surfaces-sidepanel-offscreen.md](references/ui-surfaces-sidepanel-offscreen.md) — Side panel triggers & `setPanelBehavior`, popup UI, DevTools panels, context menus, omnibox, icon generation, and offscreen/tab/desktop media capture with state locking.
- [references/permissions-csp-and-userscripts.md](references/permissions-csp-and-userscripts.md) — `permissions` vs `host_permissions`, `activeTab` & gesture-safe `permissions.request()`, CSP sandboxing (`sandbox.html`/Blob/`srcdoc`), `chrome.userScripts` (Chrome 120–138+), and `chrome.identity` OAuth.
- [references/chrome-web-store-publishing.md](references/chrome-web-store-publishing.md) — `CHROMEWEBSTORE.md` template, privacy policy guide, pre-publish review checklist, store listing copy rules, rejection recovery, and portable Python ZIP packaging.

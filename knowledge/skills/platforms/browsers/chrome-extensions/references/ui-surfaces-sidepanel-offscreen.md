<!-- Adapted from GoogleChrome/modern-web-guidance-src (Apache-2.0), Copyright Google LLC; modified for Coacus -->

# UI Surfaces: Side Panel, Popup, DevTools, Context Menus, Omnibox, Icons, and Offscreen Capture

> **Sources (`resolved 2026-12-15`):** Chrome for Developers — Side Panel (`https://developer.chrome.com/docs/extensions/reference/api/sidePanel`), Action & Popup (`https://developer.chrome.com/docs/extensions/reference/api/action`), DevTools (`https://developer.chrome.com/docs/extensions/how-to/devtools/extend-devtools`), Context Menus (`https://developer.chrome.com/docs/extensions/reference/api/contextMenus`), Omnibox (`https://developer.chrome.com/docs/extensions/reference/api/omnibox`), Offscreen (`https://developer.chrome.com/docs/extensions/reference/api/offscreen`), Tab Capture (`https://developer.chrome.com/docs/extensions/reference/api/tabCapture`).

## 1. Side Panel (`"sidePanel"` permission)

Declaring `"side_panel": { "default_path": "sidepanel/sidepanel.html" }` does NOT make it openable. Provide an explicit trigger:

```js
// Simplest: open when clicking the toolbar icon (do NOT also set default_popup!)
// Property is openPanelOnActionClick — NOT openPanelOnActionIconClick (causes synchronous TypeError)
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });

// Or manually in an event listener (action.onClicked, contextMenus.onClicked, commands.onCommand):
chrome.action.onClicked.addListener(async (tab) => {
  await chrome.sidePanel.open({ windowId: tab.windowId });
});
```

- **Per-tab customization**: `chrome.sidePanel.setOptions({ tabId, path, enabled: true })`.
- **`activeTab` trap**: clicking a button inside a side panel does NOT activate `activeTab`. Declare `"tabs"` + scoped `host_permissions` when a side panel reads or scripts the active tab.

## 2. Popup UI

- Max size: 800×600 px; closes immediately on outside click (persist state in `chrome.storage`, not memory).
- External `<script src="popup.js">` and `addEventListener()` only (CSP blocks inline scripts/handlers).
- `chrome.action.onClicked` only fires when `default_popup` is empty (`chrome.action.setPopup({ popup: '' })` toggles it dynamically).

## 3. DevTools Panels

Declare `"devtools_page": "devtools/devtools.html"` in `manifest.json`. The panel URL passed to `chrome.devtools.panels.create()` is **relative to the extension root**:

```js
// ✅ CORRECT — path from extension root
chrome.devtools.panels.create('My Panel', '', 'devtools/panel/panel.html');
```

- `chrome.devtools.*` APIs (`inspectedWindow.tabId`, `inspectedWindow.eval`, `network.onRequestFinished`, `network.getHAR`) exist only in DevTools pages/panels.
- Bridge DevTools panels to the service worker with a long-lived `chrome.runtime.connect({ name: 'devtools-panel' })` port.

## 4. Context Menus (`"contextMenus"` permission)

Create items in `chrome.runtime.onInstalled` (with `contexts`: `all`, `page`, `frame`, `selection`, `link`, `editable`, `image`, `video`, `audio`, `action`, or `tab` in Chrome 150+, `resolved 2026-12-15`). Always give visible user feedback (badge flash, notification, or injected toast) when a menu action completes.

## 5. Omnibox (`"omnibox": { "keyword": "wiki" }`)

- Handle `chrome.omnibox.onInputChanged(text, suggest)` to return `{ content, description }` items supporting `<url>`, `<match>`, and `<dim>` tags, and call `setDefaultSuggestion()`.
- Handle `chrome.omnibox.onInputEntered(text, disposition)` (`currentTab`, `newForegroundTab`, `newBackgroundTab`).

## 6. Icons & Notification Images

Every image referenced in `manifest.json` (`icons`, `default_icon`), `chrome.notifications.create()`, or `chrome.action.setIcon()` MUST exist at exact declared sizes (16×16, 48×48, 128×128 PNG for Chrome Web Store). If you cannot generate real PNG files during prototyping, omit `icons`/`default_icon` from the manifest (Chrome shows its default puzzle icon), or generate a runtime data URL via `OffscreenCanvas` for notifications.

## 7. Offscreen Documents & Media Capture (`tabCapture` / `desktopCapture`)

- **Offscreen API boundary**: offscreen documents (`chrome.offscreen.createDocument`) have ONLY `chrome.runtime.sendMessage`, `chrome.runtime.onMessage`, `chrome.runtime.getURL`, and standard Web APIs (`getUserMedia`, `MediaRecorder`, Canvas, Web Audio). Only **one** offscreen document may exist per extension at a time.
- **Tab vs. Desktop capture**:
  - Prefer `chrome.tabCapture.getMediaStreamId({ targetTabId: tab.id })` (`"tabCapture"` permission) for active-tab recording — no chooser dialog and no `"tabs"` permission needed.
  - Use `chrome.desktopCapture.chooseDesktopMedia(['screen', 'window', 'tab'], tab, cb)` (`"tabs"` + `"desktopCapture"` permissions) only when the user must choose a screen/window; passing `tab` with `tab.url` populated is mandatory from a service worker.
- **State locking**: store a state machine (`idle` → `starting` → `recording` → `stopping` → `idle`) in `chrome.storage.session` to ignore rapid double-clicks and prevent `"Cannot capture a tab with an active stream"`.
- **Saving recordings**: create a Blob URL in the offscreen document and send it via `chrome.runtime.sendMessage` to the service worker to call `chrome.downloads.download()`.

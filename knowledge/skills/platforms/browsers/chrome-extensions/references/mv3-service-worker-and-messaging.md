<!-- Adapted from GoogleChrome/modern-web-guidance-src (Apache-2.0), Copyright Google LLC; modified for Coacus -->

# MV3 Service Worker, Storage, Messaging, Content Scripts, Tabs, DNR, and Prompt API

> **Sources (`resolved 2026-12-15`):** Chrome for Developers — Service Workers (`https://developer.chrome.com/docs/extensions/develop/concepts/service-workers`), Storage (`https://developer.chrome.com/docs/extensions/reference/api/storage`), Messaging (`https://developer.chrome.com/docs/extensions/develop/concepts/messaging`), Content Scripts (`https://developer.chrome.com/docs/extensions/develop/concepts/content-scripts`), Tabs & Windows (`https://developer.chrome.com/docs/extensions/reference/api/tabs`), Declarative Net Request (`https://developer.chrome.com/docs/extensions/reference/api/declarativeNetRequest`), Prompt API (`https://developer.chrome.com/docs/ai/prompt-api`).

## 1. Service Worker Lifetime, Alarms, and Top-Level Listeners

Chrome terminates MV3 service workers after ~30 seconds of inactivity.

- **Top-level listener registration**: register every `chrome.*.addListener(...)` synchronously at module top level so Chrome can wake the SW and replay events. Never gate `addListener` behind an `async` storage check — check conditions *inside* the listener.
- **No global state**: read and write `chrome.storage` on demand instead of mutating module-level variables.
- **Alarms instead of timers**: use `chrome.alarms.create('sync', { periodInMinutes: 1 })` (minimum 0.5 minutes) and `chrome.alarms.onAlarm`.
- **One-time setup**: initialize defaults and idempotent `chrome.contextMenus.create()` inside `chrome.runtime.onInstalled`.

## 2. Storage Tier Selection (`"storage"` permission)

| Area | Persists | Syncs | Quota | Use For |
|---|---|---|---|---|
| `chrome.storage.local` | Browser restarts | No | 10 MB default | Primary extension data |
| `chrome.storage.sync` | Browser restarts | Across signed-in devices | 100 KB total, 8 KB/item, 512 items, 120 writes/min | Small user preferences (counts as off-device transmission in CWS!) |
| `chrome.storage.session` | SW restarts (cleared on browser close) | No | 10 MB default | Ephemeral locks, auth tokens, in-progress state |

Prefer `chrome.storage` over `localStorage` (which is unavailable in service workers) and subscribe to `chrome.storage.onChanged` for cross-context reactivity.

## 3. Message Passing and Long-Lived Ports

```js
// Request/response (universally compatible — IIFE + return true)
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === 'GET_DATA') {
    (async () => {
      const data = await chrome.storage.local.get('key');
      sendResponse({ data });
    })();
    return true; // keeps message channel open
  }
});

// Chrome 99+ alternative: return a Promise directly (never mix with return true / sendResponse)
chrome.runtime.onMessage.addListener((message) => {
  if (message.type === 'GET_DATA') {
    return chrome.storage.local.get('key');
  }
});
```

- **Targeting a tab's content script**: wrap `await chrome.tabs.sendMessage(tabId, msg)` in `try/catch` (the tab may have navigated or lack the script). Use a `CONTENT_READY` handshake from the content script rather than messaging immediately on `tabs.onUpdated`.
- **Long-lived channels**: use `chrome.runtime.connect({ name })` / `chrome.runtime.onConnect` for streaming or DevTools panels. Only one listener should respond per message type.

## 4. Content Scripts & Non-Blocking DOM Manipulation

- **Injection**: static via `content_scripts` in manifest (`run_at`: `document_idle` default, `document_start`, or `document_end`) or programmatic via `chrome.scripting.executeScript({ target: { tabId }, files/func })` (requires `"scripting"` + host access or `activeTab`).
- **Isolated world**: shares DOM with the host page, NOT JS globals; exempt from the page's CSP.
- **UI isolation**: namespace CSS classes or render injected UI inside Shadow DOM.
- **Main-thread hygiene**: use `TreeWalker` / `createNodeIterator` instead of regex on `innerHTML`; batch DOM edits in chunks of ~20 inside `requestAnimationFrame` followed by `if (globalThis.scheduler?.yield) await scheduler.yield()`.

## 5. Tabs, Tab Groups, and Windows

- **`"tabs"` permission** is required to read `tab.url`, `tab.title`, and `tab.favIconUrl` (otherwise they silently return `undefined`).
- **`"tabGroups"` permission** enables `chrome.tabs.group({ tabIds })` and `chrome.tabGroups.update(groupId, { title, color, collapsed })`.
- **`chrome.windows` has NO `.query()` method**: use `chrome.windows.getLastFocused({ populate: true })`, `getCurrent`, `getAll`, `get(windowId)`, `create`, `update`, or `remove`.

## 6. External API Calls

- Extension `fetch()` follows standard CORS unless the target domain is listed in `host_permissions` (never request `<all_urls>` just for one API). Content script `fetch()` always obeys the host page's CORS.
- Never hardcode API secrets in published extensions — store user-supplied keys in `chrome.storage.local` or authenticate with `chrome.identity`.

## 7. Declarative Net Request (`declarativeNetRequest`)

Declare static rulesets in `manifest.json` (`declarative_net_request.rule_resources`) or update at runtime via `chrome.declarativeNetRequest.updateDynamicRules({ addRules, removeRuleIds })`.
- Limits: 30,000 guaranteed static rules (+ shared pool up to 300,000), 30,000 dynamic rules, 5,000 session rules.
- `action.type`: `"block"`, `"redirect"`, `"allow"`, `"modifyHeaders"`, `"allowAllRequests"`, `"upgradeScheme"`.
- `onRuleMatchedDebug` works only in unpacked development with `"declarativeNetRequestFeedback"`.

## 8. Prompt API (`LanguageModel`, Chrome 138+)

Works in service worker, popup, and side panel without extra manifest permissions (remove deprecated `self.ai.languageModel` and `aiLanguageModelOriginTrial`). Extensions also get `await LanguageModel.params()`.

```js
if (globalThis.LanguageModel) {
  const availability = await LanguageModel.availability({
    expectedInputs: [{ type: 'text', languages: ['en'] }],
    expectedOutputs: [{ type: 'text', languages: ['en'] }],
  });
  if (availability !== 'unavailable') {
    const params = await LanguageModel.params();
    const session = await LanguageModel.create({
      temperature: Math.min(0.7, params.maxTemperature),
      topK: Math.min(5, params.maxTopK),
      initialPrompts: [{ role: 'system', content: 'Summarize in 3-5 bullets.' }],
    });
    for await (const chunk of session.promptStreaming(pageText)) {
      outputEl.textContent += chunk; // append chunks
    }
    session.destroy();
  }
}
```

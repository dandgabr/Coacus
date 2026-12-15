<!-- Adapted from GoogleChrome/modern-web-guidance-src (Apache-2.0), Copyright Google LLC; modified for Coacus -->

# Permissions, CSP Sandboxing, User Scripts, and Identity OAuth

> **Sources (`resolved 2026-12-15`):** Chrome for Developers — Permissions (`https://developer.chrome.com/docs/extensions/develop/concepts/declare-permissions`), Sandbox (`https://developer.chrome.com/docs/extensions/reference/manifest/sandbox`), User Scripts (`https://developer.chrome.com/docs/extensions/reference/api/userScripts`), Identity (`https://developer.chrome.com/docs/extensions/reference/api/identity`).

## 1. `permissions`, `host_permissions`, and Optional Permissions

- Keep API permissions (`"permissions": ["storage", "scripting"]`) separate from origin patterns (`"host_permissions": ["https://api.example.com/*"]`). Avoid `<all_urls>` unless strictly required.
- **`chrome.permissions.request()` gesture trap**: a UI click gesture propagates across `chrome.runtime.sendMessage` into the service worker's `onMessage` listener, but **only for that synchronous turn**. Any `await` before `chrome.permissions.request()` consumes the gesture and throws `"This function must be called during a user gesture"`:

```js
// ✅ CORRECT — call chrome.permissions.request() synchronously as the first statement
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === 'REQUEST_DOWNLOADS') {
    chrome.permissions.request({ permissions: ['downloads'] }).then(sendResponse);
    return true;
  }
});
```

Declare runtime-requested permissions under `"optional_permissions"` in `manifest.json`; check with `chrome.permissions.contains()` and revoke with `chrome.permissions.remove()`.

## 2. Extension CSP & Sandboxed Code Execution

Extension pages enforce a strict CSP blocking `eval()`, `new Function()`, `setTimeout("string")`, inline `<script>`, inline event handlers, and remote script CDNs (bundle all third-party libraries locally).

To run arbitrary user-provided HTML/CSS/JS (e.g., a code playground), use one of:
1. **Manifest sandbox page (recommended)**:
   - `manifest.json`: `{ "sandbox": { "pages": ["sandbox.html"] } }`
   - Embed `<iframe id="preview" src="sandbox.html"></iframe>` and communicate exclusively via `postMessage` (`iframe.contentDocument` throws `SecurityError`).
   - Inside `sandbox.html`, `eval()` is permitted, while `chrome.*` APIs are blocked.
2. **Blob URL** (`iframe.src = URL.createObjectURL(new Blob([html], { type: 'text/html' }))`; revoke prior URLs).
3. **`iframe.srcdoc`** (isolated origin, no `chrome.*` access).

## 3. User Scripts API (`chrome.userScripts`, Chrome 120+)

Use `chrome.userScripts` strictly for **user-provided runtime scripts** (script managers, user automation) — not extension-bundled code. Requires `"minimum_chrome_version": "120"`, `"permissions": ["userScripts"]`, and matching `host_permissions`.

### Four Non-Obvious Pitfalls
1. **Throws on property access until user opts in**: Chrome 138+ requires toggling **"Allow User Scripts"** on the extension's details page; Chrome < 138 requires Developer mode (`resolved 2026-12-15`). Always guard:
   ```js
   function isUserScriptsAvailable() {
     try { chrome.userScripts; return true; } catch { return false; }
   }
   ```
2. **Cleared on extension update**: persist script configs in `chrome.storage.local` and re-register them in `chrome.runtime.onInstalled` when `reason === chrome.runtime.OnInstalledReason.UPDATE`.
3. **Messaging requires opt-in + dedicated listener**: call `await chrome.userScripts.configureWorld({ messaging: true })` (supports `worldId` per-world isolation in Chrome 133+) and listen on `chrome.runtime.onUserScriptMessage` / `onUserScriptConnect` — NOT `onMessage`.
4. **Validation rules**: each `js` entry must have **exactly one** of `code` or `file`; script `id` cannot start with `_`. Check `getScripts({ ids })` to decide `update()` vs `register()`.
5. **One-off execution (Chrome 135+)**: `chrome.userScripts.execute({ target: { tabId }, js: [{ code }], world: 'USER_SCRIPT' })` (feature-detect `typeof chrome.userScripts.execute === 'function'`).

## 4. Authentication with `chrome.identity`

- **Google OAuth**: declare `"permissions": ["identity"]` and `"oauth2": { "client_id": "...", "scopes": [...] }`. Call `const { token } = await chrome.identity.getAuthToken({ interactive: true })` (promise form supported in Chrome 116+, `resolved 2026-12-15`). On sign-out, call `chrome.identity.removeCachedAuthToken({ token })` and optionally revoke server-side.
- **Extension ID stability**: unpacked dev IDs depend on directory path and differ from the Chrome Web Store ID. Pack once (`chrome://extensions` → Pack) to extract the public `"key"` for dev `manifest.json`, and update the Google Cloud OAuth client with the store-assigned ID after publishing.
- **Third-party OAuth (GitHub, Auth0, etc.)**: use `chrome.identity.getRedirectURL()` (`https://<extension-id>.chromiumapp.org/`) with `chrome.identity.launchWebAuthFlow({ url, interactive: true })`.

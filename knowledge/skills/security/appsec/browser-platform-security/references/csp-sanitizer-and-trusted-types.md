# Strict CSP, Sanitizer API, and Trusted Types

> **Sources (`resolved 2026-12-15`):** W3C CSP Level 3 (`https://www.w3.org/TR/CSP3/`), W3C Reporting API (`https://www.w3.org/TR/reporting-1/`), W3C Trusted Types (`https://w3c.github.io/trusted-types/dist/spec/`), WICG HTML Sanitizer API (`https://wicg.github.io/sanitizer-api/`).

## 1. Three-Phase CSP Rollout & Noise Filtering

### Phase 1: Report-Only Header + Reporting-Endpoints

```http
Reporting-Endpoints: csp-endpoint="https://reports.example.com/csp"
Content-Security-Policy-Report-Only: object-src 'none'; base-uri 'none'; script-src 'nonce-__NONCE__' 'strict-dynamic' https: 'unsafe-inline'; report-to csp-endpoint
```

When ingesting `application/reports+json` payloads on your collector, drop known non-actionable noise before alerting:
- `sourceFile` or `blockedURL` starting with `chrome-extension://`, `moz-extension://`, `safari-extension://`, `safari-web-extension://`, `about:`, or `blob:` (unless your app creates blob scripts).
- Aggregate by `(effectiveDirective, blockedURL, documentURL pathname)` with rate limits so a broken third-party widget cannot flood storage.

### Phase 2: Nonce vs. Hash Strategy

- **Server-rendered HTML (SSR)**: use per-request **nonces** (`crypto.randomBytes(16).toString('base64')`). Never cache a response containing a nonce across users in a CDN!
- **Static/CDN-cached HTML (SSG)**: use **SHA-256/SHA-384 hashes** (`'sha256-...'`) of inline bootstrap scripts combined with `'strict-dynamic'` so external dynamically loaded scripts inherit trust from the hashed loader.

---

## 2. Sanitizer API (`setHTML` and `parseHTML`)

### Safe Default Usage with Fallback

```js
function renderUntrustedHtml(element, untrustedHtml) {
  if (typeof element.setHTML === 'function') {
    // Built-in safe baseline: strips <script>, event handlers, javascript: URLs, <iframe/object/embed>
    element.setHTML(untrustedHtml);
    return;
  }
  // Fallback for browsers without native Sanitizer API
  element.innerHTML = DOMPurify.sanitize(untrustedHtml);
}
```

### Pitfall: `Document.parseHTML()` with Custom Element Allowlists

```js
// ❌ BROKEN — custom allowlist omits 'html' and 'body', producing an empty document
const doc = Document.parseHTML(untrustedDoc, {
  sanitizer: { elements: ['p', 'strong', 'a'] },
});

// ✅ CORRECT — include document shell elements when calling Document.parseHTML()
const doc = Document.parseHTML(untrustedDoc, {
  sanitizer: { elements: ['html', 'head', 'body', 'p', 'strong', 'a'] },
});
```

### Avoiding Mutation XSS (mXSS)

Never post-process sanitized HTML strings (e.g., regex linkification or wrapping in `<svg>`/`<math>` namespace tags) after sanitization. Perform all text/link transformations *before* sanitization, or build DOM nodes directly (`document.createElement` + `textContent`).

---

## 3. Trusted Types Migration Pattern

1. Deploy `Content-Security-Policy-Report-Only: require-trusted-types-for 'script'; report-to csp-endpoint`.
2. Enumerate every reported sink (`innerHTML`, `script.src`, `Function`, `document.write`).
3. Create **narrow, named policies** and lock them down in CSP with `trusted-types app-sanitizer dompurify`:
   - `createHTML`: must call a real sanitizer (never return the raw input).
   - `createScriptURL`: must validate the URL against an explicit origin/path allowlist via `new URL(input, location.origin)`.
   - `createScript`: avoid unless strictly required; never wrap user input.
4. Keep the number of policies tiny (1–3) so security reviews only audit those policy definitions instead of every sink across the codebase.

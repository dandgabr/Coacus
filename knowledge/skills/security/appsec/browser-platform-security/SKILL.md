---
name: browser-platform-security
description: >
  Guides browser-side security engineering using modern web platform defenses: 3-phase
  Strict CSP rollout with Reporting-Endpoints, native DOM XSS protection via the Sanitizer
  API (Element.setHTML/Document.parseHTML) and Trusted Types, cross-origin isolation
  (COOP/CORP/COEP, Document-Isolation-Policy), Fetch Metadata (Sec-Fetch-*), Local Network
  Access controls, Origin API boundaries, SRI with CSS url() modifiers, __Host-/__Secure-
  cookies, Clear-Site-Data, and WebSocket CSWSH Origin validation. Activates when hardening
  browser security headers, migrating to Strict CSP or Trusted Types, replacing innerHTML
  with Sanitizer API, or defending against cross-origin, CSRF, or local-network attacks.
---

# Browser Platform Security

> **Sibling Disambiguation — Load the Right Skill:**
> - **Normative application-security verification checklist and ASVS compliance levels** → `appsec-owasp-asvs`
> - **Server-side and cross-layer injection taxonomy (SQLi, SSTI, command/LDAP/XSS classes)** → `web-injection-classes`
> - **This skill (`browser-platform-security`)** → Modern browser-enforced defense primitives, staged security header rollouts, DOM XSS APIs (Sanitizer API, Trusted Types), cross-origin isolation, egress/local-network controls, and origin/cookie boundaries.

> **Version & Support Anchor (`resolved 2026-12-15`):** Grounded in W3C Content Security Policy Level 3 (`https://www.w3.org/TR/CSP3/`), W3C Trusted Types (`https://w3c.github.io/trusted-types/dist/spec/`), WICG HTML Sanitizer API (`https://wicg.github.io/sanitizer-api/`), W3C Fetch Metadata (`https://www.w3.org/TR/fetch-metadata/`), W3C Subresource Integrity (`https://www.w3.org/TR/SRI/`), WHATWG HTML & URL Living Standards (`https://html.spec.whatwg.org/`), and IETF RFC 6265bis (`https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/`). Features marked **experimental/limited support** require explicit fallback or progressive rollout.

---

## 1. Three-Phase Security Header Rollout

Never deploy enforcing Strict CSP or COOP/COEP blindly on an existing production app. Roll out in three controlled phases:

1. **Phase 1 — Observe (`Report-Only` + `Reporting-Endpoints`)**: ship `Content-Security-Policy-Report-Only` (and `Cross-Origin-Embedder-Policy-Report-Only`) wired to `Reporting-Endpoints: csp-endpoint="https://reports.example/csp"` (`report-to csp-endpoint`). Filter out browser-extension noise (`chrome-extension://`, `moz-extension://`, `safari-extension://`) and known third-party scrapers before triaging real violations.
2. **Phase 2 — Fix & Harden**: eliminate inline event handlers (`onclick=`), `eval()`, and un-nonced `<script>` tags; switch from fragile host allowlists to **Strict CSP** (`script-src 'nonce-<random>' 'strict-dynamic' https:; object-src 'none'; base-uri 'none'`). Generate a fresh cryptographically random nonce (≥ 128 bits) on every HTTP response.
3. **Phase 3 — Enforce & Monitor**: promote the header to enforcing `Content-Security-Policy` while keeping `report-to` active to catch regressions.

```http
# ❌ BROKEN — host allowlist bypassed by JSONP/Angular gadgets on allowed CDNs, plus 'unsafe-inline'
Content-Security-Policy: script-src 'self' 'unsafe-inline' https://cdn.example.com

# ✅ CORRECT — Strict CSP with per-request nonce and 'strict-dynamic'
Reporting-Endpoints: csp-endpoint="https://reports.example.com/csp"
Content-Security-Policy: object-src 'none'; base-uri 'none'; script-src 'nonce-R4nd0mPerR3qN0nc3' 'strict-dynamic' https: 'unsafe-inline'; report-to csp-endpoint
```
*(In CSP3 browsers, `'strict-dynamic'` ignores `https:` and `'unsafe-inline'`; those tokens act strictly as backwards-compatibility fallbacks for legacy browsers.)*

---

## 2. Native DOM XSS Defenses: Sanitizer API & Trusted Types

### Sanitizer API (`Element.setHTML()` / `Document.parseHTML()`)

Prefer `el.setHTML(untrusted)` over `el.innerHTML = untrusted` (experimental/growing support — feature-detect `'setHTML' in Element.prototype` and fall back to a hardened DOMPurify config where unavailable).

- **Critical pitfall (`Document.parseHTML()` allowlist)**: if you pass a custom `Sanitizer` config to `Document.parseHTML(html, { sanitizer })`, remember that `Document.parseHTML()` parses a full document — omitting `'html'` and `'body'` from a custom element allowlist strips the entire document shell!
- **Mutation XSS (mXSS) warning**: never sanitize HTML to a string, transform it with regex/DOM concatenation, and then assign to `innerHTML` — parser differentials can re-introduce executable markup. Always sanitize at the **sink** (`setHTML` or a Trusted Types policy wrapping DOMPurify).

### Trusted Types (`require-trusted-types-for 'script'`)

Trusted Types locks down dangerous DOM sinks (`innerHTML`, `outerHTML`, `script.src`, `eval`, `document.write`) so they reject raw strings and accept only typed objects produced by named, audited policies.

```js
// ❌ BROKEN — "pass-through" policy defeats the entire purpose of Trusted Types
const badPolicy = trustedTypes.createPolicy('default', {
  createHTML: (s) => s,
});

// ✅ CORRECT — allowlisted policy name in CSP + real sanitization inside createHTML
// Header: Content-Security-Policy: require-trusted-types-for 'script'; trusted-types app-sanitizer
const safePolicy = trustedTypes.createPolicy('app-sanitizer', {
  createHTML: (dirty) => DOMPurify.sanitize(dirty, { RETURN_TRUSTED_TYPE: false }),
});
container.innerHTML = safePolicy.createHTML(userMarkdownHtml);
```

See [references/csp-sanitizer-and-trusted-types.md](references/csp-sanitizer-and-trusted-types.md) for nonce wiring, report deduplication, and Trusted Types migration recipes.

---

## 3. Cross-Origin Isolation, Fetch Metadata, and Local Network Access

- **Cross-Origin Isolation (`COOP` + `COEP` + `CORP`)**: set `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Embedder-Policy: credentialless` (or `require-corp`), and `Cross-Origin-Resource-Policy: same-origin` (or `same-site`) on sensitive endpoints to mitigate Spectre-class side channels and unlock `SharedArrayBuffer`.
- **`Document-Isolation-Policy: isolate-and-credentialless`** (experimental/limited support): enables cross-origin isolation per document without requiring every third-party iframe to deploy COEP.
- **Fetch Metadata CSRF defense (`Sec-Fetch-Site`, `Sec-Fetch-Mode`, `Sec-Fetch-Dest`)**: reject cross-site state-changing requests (`Sec-Fetch-Site: cross-site`) on the server unless explicitly whitelisted (e.g., OAuth callbacks, public GET navigations). **Always send `Vary: Sec-Fetch-Site, Sec-Fetch-Mode, Sec-Fetch-Dest`** when responses differ by Fetch Metadata so shared caches/CDNs do not poison responses.
- **Local Network Access (LNA)** (experimental/evolving Chromium permission model): requests from public sites to private/loopback addresses require explicit permissions (`local-network` / `loopback-network` Permissions-Policy) and `fetch(url, { targetAddressSpace: 'loopback' | 'local' })` opt-in rather than silent SSRF-via-browser.
- **`Connection-Allowlist`** (experimental/early proposal): declarative response header restricting outbound network connections from a document; treat as experimental defense-in-depth, not a replacement for `connect-src`.

---

## 4. Integrity, Origin Boundaries, Cookies, and WebSockets

- **`Origin` API** (`Origin.from(value)` / `origin.isSameOrigin(other)` / `origin.isSameSite(other)`, experimental/growing support; fall back to `new URL(str).origin`): **never compare opaque origins with string equality** (`"null" === "null"` is `true` in JS, falsely equating two sandboxed iframes!). `origin.opaque` or rejecting `origin === 'null'` prevents sandbox-origin confusion.
- **Subresource Integrity (SRI) + CSS `url()` modifiers**: pin third-party `<script>` and `<link rel="stylesheet">` with `integrity="sha384-..."` and `crossorigin="anonymous"`. Where supported (experimental CSS Values 5), CSS `url("..." integrity("sha384-...") cross-origin(anonymous) referrer-policy(no-referrer))` brings SRI and CORS control to CSS-loaded resources.
- **Cookie prefixes**: use `__Host-` with `Secure`, `Path=/`, `SameSite=Lax`, and HTTP-only session flags (**no `Domain` attribute**) so compromised subdomains cannot overwrite session cookies; use `__Secure-` when a `Domain` attribute is genuinely required.
- **Logout cleanup**: send `Clear-Site-Data: "cookies", "storage"` (and `"cache"` when needed) on logout/account-switch endpoints so client-side state is atomically purged.
- **WebSocket CSWSH protection**: browsers do NOT enforce CORS preflights on WebSocket handshakes and automatically attach cookies. **Always validate the HTTP `Origin` header on the server during the WebSocket upgrade** against an exact allowlist of trusted origins.

---

## 5. Deep References

- [references/csp-sanitizer-and-trusted-types.md](references/csp-sanitizer-and-trusted-types.md) — 3-phase CSP rollout, noise filtering, Sanitizer API (`setHTML`/`parseHTML`) pitfalls, and Trusted Types policy engineering.
- [references/isolation-egress-and-integrity.md](references/isolation-egress-and-integrity.md) — COOP/CORP/COEP, `Document-Isolation-Policy`, Fetch Metadata middleware + `Vary`, Local Network Access, `Origin` API, SRI + CSS `url()`, `__Host-` cookies, `Clear-Site-Data`, and WebSocket `Origin` validation.

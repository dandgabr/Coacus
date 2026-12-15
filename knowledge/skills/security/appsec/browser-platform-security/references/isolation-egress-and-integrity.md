# Cross-Origin Isolation, Fetch Metadata, LNA, Integrity, and Origin Boundaries

> **Sources (`resolved 2026-12-15`):** WHATWG HTML — Cross-Origin Opener/Embedder Policy (`https://html.spec.whatwg.org/`), W3C Fetch Metadata (`https://www.w3.org/TR/fetch-metadata/`), W3C Subresource Integrity (`https://www.w3.org/TR/SRI/`), WICG Local Network Access (`https://wicg.github.io/local-network-access/`), W3C Clear Site Data (`https://www.w3.org/TR/clear-site-data/`), IETF RFC 6265bis (`https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/`).

## 1. Cross-Origin Isolation Headers

```http
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Embedder-Policy: credentialless
Cross-Origin-Resource-Policy: same-origin
```

- Use `COEP: credentialless` before `require-corp` when embedding third-party images/assets that do not send `Cross-Origin-Resource-Policy: cross-origin` — `credentialless` loads no-CORS subresources without credentials while still enabling `crossOriginIsolated`.
- **`Document-Isolation-Policy: isolate-and-credentialless`** (experimental/limited support): isolates the document into its own agent cluster without requiring COEP on parent/child frames, making incremental adoption across embedded apps viable.

---

## 2. Fetch Metadata Resource Isolation Policy

Apply this server-side middleware before routing authenticated endpoints:

```js
function enforceFetchMetadata(req, res, next) {
  // Always vary caches on Fetch Metadata headers when branching behavior
  res.setHeader('Vary', 'Sec-Fetch-Site, Sec-Fetch-Mode, Sec-Fetch-Dest');

  const site = req.headers['sec-fetch-site'];
  const mode = req.headers['sec-fetch-mode'];
  const dest = req.headers['sec-fetch-dest'];

  // Allow clients that do not send Fetch Metadata (non-browser API clients)
  if (!site) return next();

  // Allow same-origin, same-site (if intended), and user-initiated browser navigation
  if (site === 'same-origin' || site === 'none') return next();

  // Allow top-level cross-site GET navigations (e.g., clicking a link from search/email)
  if (mode === 'navigate' && req.method === 'GET' && !['object', 'embed'].includes(dest)) {
    return next();
  }

  return res.status(403).json({ error: 'Cross-site request blocked by Fetch Metadata policy' });
}
```

---

## 3. Local Network Access (LNA) and Egress Controls

Modern Chromium restricts public origins from silently probing `127.0.0.1`, `localhost`, or RFC 1918 LAN devices:

- **Permissions-Policy delegation**: allow local access only on origins that genuinely communicate with local hardware/daemons (e.g., POS printers, local dev bridges):
  ```http
  Permissions-Policy: local-network=(self), loopback-network=(self)
  ```
- **Explicit `targetAddressSpace` on `fetch()`** (experimental/limited support):
  ```js
  await fetch('http://127.0.0.1:8080/health', { targetAddressSpace: 'loopback' });
  ```
- **`Connection-Allowlist`** (experimental proposal): when testing experimental egress allowlists, keep `Content-Security-Policy: connect-src` as the authoritative cross-browser enforcement layer.

---

## 4. `Origin` API, SRI + CSS `url()`, Cookies, `Clear-Site-Data`, and WebSockets

### Safe Origin Comparison (Opaque `"null"` Trap)

```js
// ❌ BROKEN — two different sandboxed iframes both serialize to "null"
if (event.origin === window.origin) { /* TRUE for two unrelated sandboxed frames! */ }

// ✅ CORRECT — use Origin API when available, or explicitly reject opaque "null"
function isTrustedSameOrigin(candidateOrigin, expectedOrigin = window.origin) {
  if (typeof globalThis.Origin?.from === 'function') {
    const a = Origin.from(candidateOrigin);
    const b = Origin.from(expectedOrigin);
    return !a.opaque && a.isSameOrigin(b);
  }
  return candidateOrigin !== 'null' && candidateOrigin === expectedOrigin;
}
```

### SRI and CSS `url()` Modifiers

```html
<script
  src="https://cdn.example.com/lib.min.js"
  integrity="sha384-BASE64_DIGEST"
  crossorigin="anonymous"></script>
```

For CSS-fetched assets in engines supporting CSS Values Level 5 modifiers (experimental/limited support):
```css
@font-face {
  font-family: "Brand";
  src: url("https://cdn.example.com/brand.woff2" integrity("sha384-BASE64_DIGEST") cross-origin(anonymous) referrer-policy(no-referrer));
}
```

### `__Host-` / `__Secure-` Cookies and `Clear-Site-Data`

```http
# Session cookie — locked to exact host, HTTPS-only, path /, inaccessible to JS
Set-Cookie: __Host-session=<opaque-id>; Secure; HttpOnly; Path=/; SameSite=Lax

# Logout response — clears cookies and origin storage atomically
Clear-Site-Data: "cookies", "storage"
```

### WebSocket CSWSH Defense

```js
// Server-side WebSocket upgrade handler
const ALLOWED_ORIGINS = new Set(['https://app.example.com']);

server.on('upgrade', (req, socket, head) => {
  const origin = req.headers.origin;
  if (!origin || !ALLOWED_ORIGINS.has(origin)) {
    socket.write('HTTP/1.1 403 Forbidden\r\n\r\n');
    socket.destroy();
    return;
  }
  wss.handleUpgrade(req, socket, head, (ws) => wss.emit('connection', ws, req));
});
```

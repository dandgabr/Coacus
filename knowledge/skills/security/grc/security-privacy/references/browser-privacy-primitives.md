# Browser Privacy Primitives

Client-side web platform controls for minimizing cross-site tracking, capability overreach, passive fingerprinting, and residual client state. Standards and browser support notes were resolved against W3C, IETF, WHATWG, and MDN (`resolved 2026-12-15`).

---

## 1. CHIPS — Partitioned Cookies (`Partitioned`)

Cookies Having Independent Partitioned State (CHIPS) bind a third-party cookie to the **top-level site** (eTLD+1), preventing cross-site tracking while keeping legitimate embedded widgets (chat, checkout, support iframes) functional:

```http
Set-Cookie: __Host-embed_session=<opaque>; Secure; HttpOnly; Path=/; SameSite=None; Partitioned
```

- Always combine `Partitioned` with `Secure`, `SameSite=None`, and the `__Host-` prefix when possible.
- Partitioned cookies cannot correlate a user across two different top-level sites.

---

## 2. FedCM — Federated Credential Management API

FedCM (W3C FedID CG) provides browser-mediated federated sign-in without relying on third-party cookies or bounce-tracking redirects:

- The browser fetches IdP metadata (`/.well-known/web-identity`), displays a native account chooser, and mediates consent before sharing an ID assertion with the Relying Party.
- Prevents the IdP from silently observing every site the user visits (tracking via third-party cookies or hidden iframes).
- **Support note (`resolved 2026-12-15`)**: shipped in Chromium; evolving standardization in W3C FedID CG with ongoing cross-browser work — keep standard OIDC redirect fallback available.

---

## 3. `Permissions-Policy`

Restrict powerful browser features for both the top-level document and embedded third-party iframes using the `Permissions-Policy` HTTP response header and the iframe `allow` attribute:

```http
Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()
```

- Deny unused features globally with `()` by default; delegate explicitly to trusted origins (`camera=(self "https://video.example.com")`) only where required.
- Limits blast radius if a third-party script or XSS payload attempts to invoke hardware sensors or privacy-sensitive APIs.

---

## 4. `Referrer-Policy`

Prevent sensitive URL paths, query tokens, or internal identifiers from leaking to third-party origins in the `Referer` header:

- Default baseline: `Referrer-Policy: strict-origin-when-cross-origin` (sends full URL same-origin, origin only cross-origin over HTTPS, nothing on HTTPS → HTTP downgrade).
- Sensitive flows (password resets, magic links, private admin URLs): `Referrer-Policy: no-referrer`.

---

## 5. User-Agent Client Hints (UA-CH) and Anti-Fingerprinting

Modern browsers reduce the legacy `User-Agent` string to limit passive fingerprinting. High-entropy details (exact OS version, CPU architecture, full browser version) require explicit opt-in via Client Hints:

- Low-entropy hints (`Sec-CH-UA`, `Sec-CH-UA-Mobile`, `Sec-CH-UA-Platform`) are sent by default.
- Request high-entropy hints (`Accept-CH: Sec-CH-UA-Full-Version-List, Sec-CH-UA-Platform-Version`) **only** when strictly needed (for example, OS-specific installer downloads), and avoid delegating them to third-party subresources.
- Never combine UA-CH with canvas/WebGL/font enumeration to construct persistent device fingerprints without explicit legal basis and consent.

---

## 6. Façade Pattern for Third-Party Embeds

Third-party embeds (video players, interactive maps, social widgets, support chat) immediately leak the user's IP address, set cookies, and execute unvetted JavaScript on page load.

- **Façade pattern**: render a static, first-party preview (local thumbnail image, accessible `<button>`, and clear disclosure of the third-party provider).
- Load the third-party iframe or script **only** after explicit user click/consent.
- Reduces both third-party data leakage and Core Web Vitals overhead (LCP/INP/TBT).

---

## 7. `Clear-Site-Data`

Guarantee complete client-side state purge on logout, session revocation, or account deletion by returning the `Clear-Site-Data` response header over HTTPS:

```http
Clear-Site-Data: "cache", "cookies", "storage", "executionContexts"
```

- Clears HTTP cache, cookies, `localStorage`, `sessionStorage`, IndexedDB, Service Worker registrations, and active browsing contexts for the origin.
- Especially valuable on shared/kiosk devices and high-assurance enterprise apps to prevent post-logout residual PII.

---

## 8. Experimental PEPC — `<permission>` Element

Page-Embedded Permission Control (PEPC) introduces an HTML `<permission type="camera microphone">` element rendered and styled within browser-enforced constraints (minimum contrast, unobstructed visibility, explicit click) to prevent clickjacking and permission-prompt fatigue.

- **Support caveat (`resolved 2026-12-15`)**: experimental / Chromium-only origin trial and incubation (WICG). Treat as progressive enhancement with standard `navigator.permissions` / `getUserMedia` fallback; do not assume cross-browser availability.

---

## Version Sources

- **CHIPS (IETF / PrivacyCG)** (`resolved 2026-12-15`) — https://privacycg.github.io/CHIPS/
- **FedCM (W3C FedID CG)** (`resolved 2026-12-15`) — https://fedidcg.github.io/FedCM/
- **W3C Permissions Policy & Referrer Policy** (`resolved 2026-12-15`) — https://www.w3.org/TR/permissions-policy-1/ and https://www.w3.org/TR/referrer-policy/
- **W3C Clear Site Data & WICG PEPC** (`resolved 2026-12-15`) — https://www.w3.org/TR/clear-site-data/ and https://github.com/WICG/PEPC

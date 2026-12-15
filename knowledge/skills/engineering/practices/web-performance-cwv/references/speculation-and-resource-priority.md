# Speculation Rules, Resource Priority, and bfcache Hygiene

> **Sources (`resolved 2026-12-15`):** WICG Speculation Rules (`https://wicg.github.io/nav-speculation/speculation-rules.html`), WHATWG HTML Fetch Priority (`https://html.spec.whatwg.org/multipage/urls-and-fetching.html#fetch-priority-attributes`), W3C CSS Containment Level 2 (`https://www.w3.org/TR/css-contain-2/#content-visibility`), web.dev bfcache (`https://web.dev/articles/bfcache`).

## 1. Speculation Rules: `prefetch` vs `prerender`

| Mode | What Browser Does | Memory / Server Cost | Best For |
|---|---|---|---|
| **`prefetch`** | Downloads top-level HTML document into memory cache without executing JS or fetching subresources | Low | Broad link sets (article lists, product grids, navigation menus) |
| **`prerender`** | Renders the target page in a hidden renderer process (HTML + subresources + JS) for 0 ms LCP on click | Higher | High-confidence next pages (pagination "Next", top search result, primary CTA) |

### Eagerness Tuning

- **`conservative`**: triggers on `pointerdown` / `touchstart` (lowest waste, still saves ~100–200 ms).
- **`moderate`** (recommended default for document rules): triggers on pointer hover (~200 ms) or `pointerdown`.
- **`eager`**: triggers on slight hover/viewport proximity — reserve for small, curated URL lists.
- **`immediate`**: triggers as soon as the rule is parsed — use ONLY for a single guaranteed next step (e.g., paginated checkout step).

### Handling Prerendered Page Activation

Do not fire analytics pageviews or autoplay media while `document.prerendering` is `true` — wait for activation:

```js
function onPageActivated(callback) {
  if (document.prerendering) {
    document.addEventListener('prerenderingchange', callback, { once: true });
  } else {
    callback();
  }
}

onPageActivated(() => {
  trackPageView();
});
```

### Server-Side Awareness

Chromium sends `Sec-Purpose: prefetch` or `Sec-Purpose: prefetch;prerender` on speculative requests. Never execute side effects on `GET` endpoints, and return `Vary: Sec-Purpose` only if response content differs based on that header.

---

## 2. Resource Prioritization (`fetchpriority` & Preload Hygiene)

- **Hero `<img>`**: `fetchpriority="high"` + omit `loading="lazy"`.
- **LCP background image (CSS `background-image`)**: if you cannot switch it to an `<img>`, add `<link rel="preload" as="image" href="/hero.webp" fetchpriority="high">` in `<head>`.
- **De-prioritize competing assets**: set `fetchpriority="low"` on below-the-fold carousel slides and non-critical `fetch()` calls (`fetch('/api/recommendations', { priority: 'low' })`).
- **Preconnect budget**: limit `<link rel="preconnect">` to the 1–3 critical third-party origins needed for LCP (fonts, image CDN).

---

## 3. `content-visibility: auto` and CLS Safety

```css
/* ❌ BROKEN — missing contain-intrinsic-size causes scrollbar jumps as user scrolls */
.feed-section {
  content-visibility: auto;
}

/* ✅ CORRECT — auto remembers rendered height once visited and estimates 600px before */
.feed-section {
  content-visibility: auto;
  contain-intrinsic-size: auto 600px;
}
```

Never apply `content-visibility: auto` to the LCP hero or above-the-fold navigation — it adds containment overhead with zero benefit for visible elements.

---

## 4. Back/Forward Cache (bfcache) Checklist

Instant Back/Forward navigations yield ~0 ms LCP and CLS. Avoid the top bfcache blockers:

1. **Never attach `unload` listeners** (and avoid `beforeunload` unless protecting genuinely unsaved form data, removing it as soon as the form is saved).
2. **Avoid `Cache-Control: no-store` on HTML pages unless strict privacy requires it** — use `Cache-Control: no-cache` (revalidates with server while remaining bfcache-eligible).
3. **Close open WebSockets, IndexedDB transactions, and Web Locks on `pagehide`** and reconnect on `pageshow` when `event.persisted === true`.

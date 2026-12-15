# Telemetry (`fetchLater`), `scrollend`, and Offscreen Pausing

> **Sources (`resolved 2026-12-15`):** WICG `fetchLater` API (`https://wicg.github.io/pending-beacon/`), W3C CSSOM View `scrollend` (`https://drafts.csswg.org/cssom-view/#eventdef-document-scrollend`), WHATWG Page Visibility (`https://html.spec.whatwg.org/multipage/interaction.html#page-visibility`), MDN Web Docs (`https://developer.mozilla.org/`).

## 1. Reliable Exit Beacons with `fetchLater()`

`fetchLater()` schedules a browser-managed beacon that fires automatically when the document is destroyed or after `activateAfter` ms — without blocking bfcache or risking `pagehide` truncation (experimental/limited support; always keep a `visibilitychange` + `sendBeacon` fallback).

```js
let pendingBeacon = null;

function queueRumPayload(payload) {
  const body = JSON.stringify(payload);

  if (typeof globalThis.fetchLater === 'function') {
    // Abort previous unsent beacon and replace with updated snapshot
    pendingBeacon?.abort();
    const ac = new AbortController();
    pendingBeacon = ac;
    fetchLater('/api/rum', {
      method: 'POST',
      body,
      headers: { 'Content-Type': 'application/json' },
      activateAfter: 60_000,
      signal: ac.signal,
    });
    return;
  }

  // Fallback: flush on visibilitychange (bfcache-safe, works on mobile)
  latestFallbackPayload = body;
}

let latestFallbackPayload = null;
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden' && latestFallbackPayload) {
    navigator.sendBeacon('/api/rum', new Blob([latestFallbackPayload], { type: 'application/json' }));
    latestFallbackPayload = null;
  }
});
```

**Quota caveat:** `fetchLater()` shares a strict per-origin pending-beacon quota (~64 KiB across pending requests). Keep payloads compact and abort/replace superseded snapshots rather than queuing dozens of beacons.

---

## 2. Settled Scroll Detection with `scrollend`

Replace manual `scroll` + `setTimeout` debounce hacks with the native `scrollend` event:

```js
function onScrollSettled(scroller, handler) {
  if ('onscrollend' in window) {
    scroller.addEventListener('scrollend', handler, { passive: true });
    return () => scroller.removeEventListener('scrollend', handler);
  }
  let timer;
  const fallback = () => {
    clearTimeout(timer);
    timer = setTimeout(handler, 120);
  };
  scroller.addEventListener('scroll', fallback, { passive: true });
  return () => {
    clearTimeout(timer);
    scroller.removeEventListener('scroll', fallback);
  };
}
```

---

## 3. Pausing Offscreen and Background-Tab Work

Unpaused `requestAnimationFrame` loops, WebGL canvases, and polling timers burn battery and steal CPU from foreground tabs:

```js
class OffscreenAwareLoop {
  #running = false;
  #visibleInViewport = true;
  #rafId = 0;

  constructor(element, tick) {
    this._tick = tick;
    this._io = new IntersectionObserver(([entry]) => {
      this.#visibleInViewport = entry.isIntersecting;
      this.#sync();
    });
    this._io.observe(element);
    document.addEventListener('visibilitychange', this.#sync);
  }

  #sync = () => {
    const shouldRun = this.#visibleInViewport && document.visibilityState === 'visible';
    if (shouldRun && !this.#running) {
      this.#running = true;
      const frame = (t) => {
        if (!this.#running) return;
        this._tick(t);
        this.#rafId = requestAnimationFrame(frame);
      };
      this.#rafId = requestAnimationFrame(frame);
    } else if (!shouldRun && this.#running) {
      this.#running = false;
      cancelAnimationFrame(this.#rafId);
    }
  };

  destroy() {
    this.#running = false;
    cancelAnimationFrame(this.#rafId);
    this._io.disconnect();
    document.removeEventListener('visibilitychange', this.#sync);
  }
}
```

---

## 4. Streaming HTML / Early Flush for LCP

When server-rendering pages with slow backend queries:
- Flush `<head>` (including critical CSS and LCP image `<link rel="preload" as="image" fetchpriority="high">`) immediately (or send `103 Early Hints`) before awaiting slow personalized data.
- Keep streamed suspense fallbacks sized with explicit `min-block-size` or `aspect-ratio` so late-arriving chunks do not trigger CLS.

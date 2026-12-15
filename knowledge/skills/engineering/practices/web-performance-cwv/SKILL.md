---
name: web-performance-cwv
description: >
  Guides browser-side Core Web Vitals (LCP, INP, CLS) optimization using modern web platform
  APIs: scheduler.yield(), Prioritized Task Scheduling (scheduler.postTask/TaskController),
  Long Animation Frames (LoAF) and web-vitals attribution, Speculation Rules
  (prefetch/prerender), fetchpriority, content-visibility: auto, fetchLater(), scrollend,
  and offscreen work pausing. Activates when diagnosing or fixing poor LCP, INP, or CLS,
  breaking up main-thread long tasks, configuring Speculation Rules, or instrumenting RUM
  telemetry in web applications.
---

# Web Performance & Core Web Vitals

> **Sibling Disambiguation — Load the Right Skill:**
> - **Backend, network, database, and distributed tail-latency budgets** → `latency-engineering`
> - **JavaScript runtime, V8/Node.js memory, GC, and algorithmic micro-optimization** → `javascript-high-performance`
> - **This skill (`web-performance-cwv`)** → Browser rendering pipeline, Core Web Vitals (LCP, INP, CLS), main-thread scheduling APIs, Speculation Rules, resource prioritization, and browser RUM telemetry.

> **Version & Support Anchor (`resolved 2026-12-15`):** Grounded in W3C Web Performance Working Group specs (`https://www.w3.org/groups/wg/webperf/`), WICG Speculation Rules (`https://wicg.github.io/nav-speculation/speculation-rules.html`), WICG Prioritized Task Scheduling (`https://wicg.github.io/scheduling-apis/`), web.dev Core Web Vitals thresholds (`https://web.dev/articles/vitals`), and MDN Web Docs (`https://developer.mozilla.org/`).

---

## 1. Core Web Vitals Targets (75th Percentile Field Data)

| Metric | Good | Needs Improvement | Poor | Primary Levers |
|---|---|---|---|---|
| **LCP** (Largest Contentful Paint) | ≤ 2.5 s | 2.5–4.0 s | > 4.0 s | Fast TTFB, discoverable HTML `<img>`, `fetchpriority="high"`, no `loading="lazy"` on hero, Speculation Rules |
| **INP** (Interaction to Next Paint) | ≤ 200 ms | 200–500 ms | > 500 ms | `scheduler.yield()`, `scheduler.postTask()`, defer non-visual work, reduce DOM size / forced reflows |
| **CLS** (Cumulative Layout Shift) | ≤ 0.1 | 0.1–0.25 | > 0.25 | Explicit `width`/`height` or `aspect-ratio`, reserved ad/embed slots, font metric overrides, `scrollbar-gutter: stable` |

Always optimize against **field data (RUM / CrUX)** first; lab scores (Lighthouse) miss real-user interactions (INP) and bfcache/prerender hits.

---

## 2. INP & Main-Thread Scheduling

Every interaction breaks into three subparts: **Input Delay** (blocked by an ongoing task) + **Processing Duration** (event callbacks) + **Presentation Delay** (style, layout, paint).

### Yielding with `scheduler.yield()`

Use `scheduler.yield()` inside long event handlers or loops so urgent user input and paint frames run before your continuation resumes — unlike `setTimeout(0)`, `scheduler.yield()` inherits prioritized continuation instead of dropping to the back of the macrotask queue.

```js
// ❌ BROKEN — monolithic loop blocks paint and next user input for hundreds of ms
function processItems(items) {
  for (const item of items) expensiveWork(item);
}

// ✅ CORRECT — cooperative yielding with graceful fallback
async function yieldToMain() {
  if (globalThis.scheduler?.yield) {
    return scheduler.yield();
  }
  return new Promise((resolve) => setTimeout(resolve, 0));
}

async function processItems(items) {
  let lastYield = performance.now();
  for (const item of items) {
    expensiveWork(item);
    if (performance.now() - lastYield >= 32) {
      await yieldToMain();
      lastYield = performance.now();
    }
  }
}
```

### Priority Lanes (`scheduler.postTask()` + `TaskController`)

Separate work into three priority lanes:
- `user-blocking`: immediate UI feedback for the active interaction.
- `user-visible`: standard rendering updates (default).
- `background`: analytics, prefetching, non-urgent indexing.

Use `TaskController` to abort stale work (e.g., superseded search-as-you-type queries) or dynamically reprioritize tasks when a panel becomes visible. See [references/inp-and-scheduling.md](references/inp-and-scheduling.md) for LoAF (`long-animation-frame`) attribution and `web-vitals/attribution` recipes.

---

## 3. LCP, Resource Priority, and Speculation Rules

### LCP Hero Checklist

```html
<!-- ❌ BROKEN — lazy-loading or JS-injected hero image delays LCP discovery -->
<img src="/hero.webp" loading="lazy" alt="Hero">

<!-- ✅ CORRECT — discoverable in initial HTML, high fetch priority, explicit dimensions -->
<img src="/hero.webp" fetchpriority="high" decoding="async" width="1200" height="675" alt="Hero">
```

- **Never apply `loading="lazy"` to above-the-fold LCP images.**
- **Reserve `fetchpriority="high"` for the single LCP resource** (and `fetchpriority="low"` for offscreen carousels or secondary scripts) so you do not dilute priority hints.
- **Avoid `content-visibility: auto` on above-the-fold content**: use it on below-the-fold sections WITH `contain-intrinsic-size: auto <height>` to skip offscreen layout/paint while preventing scrollbar jumps.

### Speculation Rules (`prefetch` and `prerender`)

Speculation Rules (`<script type="speculationrules">`) deliver near-instant MPA navigations (Chromium; safely ignored as progressive enhancement elsewhere).

```html
<script type="speculationrules">
{
  "prefetch": [{
    "where": {
      "and": [
        { "href_matches": "/*" },
        { "not": { "href_matches": "/logout*" } },
        { "not": { "href_matches": "/cart/add*" } },
        { "not": { "selector_matches": "[rel~=nofollow], [data-no-prerender]" } }
      ]
    },
    "eagerness": "moderate"
  }]
}
</script>
```

**Mandatory safety rule:** ALWAYS exclude state-changing URLs (`/logout`, `/checkout`, `/delete`, `/add-to-cart`) and use `eagerness: "moderate"` (hover/pointerdown) or `"conservative"` (pointerdown) rather than `"immediate"` for broad document rules to avoid wasting bandwidth and server load. See [references/speculation-and-resource-priority.md](references/speculation-and-resource-priority.md).

---

## 4. Telemetry, Scroll Efficiency, and Offscreen Pausing

- **Reliable exit telemetry (`fetchLater()`)**: replaces fragile `unload`/`beforeunload` handlers (which also break bfcache!) with browser-managed deferred beacons (`fetchLater(url, { body, activateAfter })`, experimental/limited support — fall back to `visibilitychange` + `navigator.sendBeacon()`).
- **Avoid `unload` listeners completely**: registering `window.addEventListener('unload', ...)` disqualifies the page from Back/Forward Cache (bfcache).
- **Use `scrollend` instead of debounced `scroll` timers** (with feature detection `'onscrollend' in window`) to detect settled scroll/carousel positions without main-thread churn.
- **Pause offscreen work**: stop canvas/WebGL loops, polling, and animations when `document.visibilityState === 'hidden'` or elements leave the viewport (`IntersectionObserver`).

---

## 5. Deep References

- [references/inp-and-scheduling.md](references/inp-and-scheduling.md) — INP subpart diagnosis, Long Animation Frames (LoAF), `web-vitals/attribution`, `scheduler.yield()`, and `TaskController` abort/reprioritization patterns.
- [references/speculation-and-resource-priority.md](references/speculation-and-resource-priority.md) — Speculation Rules (`prefetch` vs `prerender`, `eagerness`, `prerenderingchange`), `fetchpriority`, `content-visibility: auto`, and bfcache hygiene.
- [references/telemetry-and-streaming.md](references/telemetry-and-streaming.md) — `fetchLater()` with `sendBeacon` fallback, `scrollend`, offscreen pausing, and streaming HTML/SSR flush patterns.

# INP Diagnosis, LoAF, and Main-Thread Scheduling

> **Sources (`resolved 2026-12-15`):** W3C Long Animation Frames API (`https://w3c.github.io/long-animation-frames/`), WICG Prioritized Task Scheduling (`https://wicg.github.io/scheduling-apis/`), web.dev Optimize INP (`https://web.dev/articles/optimize-inp`), `web-vitals` library (`https://github.com/GoogleChrome/web-vitals`).

## 1. Diagnosing INP Subparts with `web-vitals/attribution`

Always capture INP attribution in RUM so you know *which* subpart failed before touching code:

```js
import { onINP } from 'web-vitals/attribution';

onINP((metric) => {
  const { interactionTarget, inputDelay, processingDuration, presentationDelay, longAnimationFrameEntries } =
    metric.attribution;

  sendTelemetry({
    name: 'INP',
    value: metric.value,
    target: interactionTarget,
    inputDelay,
    processingDuration,
    presentationDelay,
    scripts: longAnimationFrameEntries.flatMap((e) =>
      e.scripts.map((s) => ({ invoker: s.invoker, sourceURL: s.sourceURL, duration: s.duration }))
    ),
  });
});
```

| Dominant Subpart | Root Cause | Primary Fix |
|---|---|---|
| **Input Delay** | Another long task was already running on the main thread when the user tapped/clicked | Break up hydration, third-party scripts, and background loops with `scheduler.yield()` |
| **Processing Duration** | The interaction's own event handlers ran too long | Run minimal UI state update first, then yield before analytics, filtering, or storage writes |
| **Presentation Delay** | Expensive style recalculation, layout thrashing, or huge DOM paint after JS finished | Eliminate forced synchronous layouts (read-then-write), virtualize large lists, apply `content-visibility: auto` to offscreen sections |

---

## 2. Direct Long Animation Frame (LoAF) Observation

When you need script-level attribution without a wrapper library (Chromium; feature-detect via `PerformanceObserver.supportedEntryTypes`):

```js
if (PerformanceObserver.supportedEntryTypes?.includes('long-animation-frame')) {
  const observer = new PerformanceObserver((list) => {
    for (const entry of list.getEntries()) {
      if (entry.blockingDuration > 50) {
        const culprits = entry.scripts
          .filter((s) => s.duration > 30)
          .map((s) => ({
            invoker: s.invoker,
            sourceURL: s.sourceURL,
            sourceFunctionName: s.sourceFunctionName,
            duration: Math.round(s.duration),
            forcedStyleAndLayoutDuration: Math.round(s.forcedStyleAndLayoutDuration),
          }));
        reportLoAF({ duration: entry.duration, blockingDuration: entry.blockingDuration, culprits });
      }
    }
  });
  observer.observe({ type: 'long-animation-frame', buffered: true });
}
```

Watch `forcedStyleAndLayoutDuration`: a high value directly pinpoints layout thrashing (reading `offsetHeight`/`getBoundingClientRect()` immediately after mutating styles inside a loop).

---

## 3. Prioritized Task Scheduling (`scheduler.postTask` + `TaskController`)

Use `TaskController` to cancel superseded work (like typeahead filtering) and keep non-critical work in the `background` lane:

```js
let activeController = null;

function onSearchInput(query) {
  // 1. Cancel any stale queued search task
  activeController?.abort();
  activeController = new TaskController({ priority: 'user-visible' });

  // 2. Schedule the search work with abort signal
  if (globalThis.scheduler?.postTask) {
    scheduler.postTask(() => renderSearchResults(query), {
      signal: activeController.signal,
    }).catch((err) => {
      if (err.name !== 'AbortError') throw err;
    });
  } else {
    renderSearchResults(query);
  }
}

// Defer non-urgent telemetry to the lowest priority lane
function scheduleAnalytics(event) {
  if (globalThis.scheduler?.postTask) {
    scheduler.postTask(() => flushAnalytics(event), { priority: 'background' });
  } else {
    (globalThis.requestIdleCallback ?? setTimeout)(() => flushAnalytics(event));
  }
}
```

### Paint-First Pattern for Heavy Interactions

When a click opens a panel AND performs heavy data work:
1. Update the visible state synchronously (e.g., show loading skeleton or toggle active button class).
2. Yield so the browser paints that visual confirmation (`await yieldToMain()`).
3. Perform the heavier computation, yielding periodically if it exceeds ~32 ms.

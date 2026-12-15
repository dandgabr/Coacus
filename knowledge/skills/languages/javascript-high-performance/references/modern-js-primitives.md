# Modern JavaScript Primitives for Performance and Reliability

Modern ECMAScript and Web Platform APIs replace fragile utility libraries and error-prone boilerplate with engine-optimized primitives. Prefer native primitives over third-party helpers unless profiling shows a concrete bottleneck.

Browser and runtime support claims below were resolved against ECMA-262, WHATWG, and MDN Web Docs (`resolved 2026-12-15`).

---

## 1. Deep Cloning: `structuredClone()` and Its Gotchas

`structuredClone(value, { transfer })` performs a deep copy using the HTML structured clone algorithm (Baseline widely available, WHATWG HTML Standard).

- **What it handles well**: cyclic object graphs, `Map`, `Set`, `Date`, `RegExp`, `ArrayBuffer`, typed arrays, `Blob`, `File`, and `Error` instances.
- **Zero-copy transfer**: pass `{ transfer: [buffer] }` to move `ArrayBuffer` ownership without copying bytes (the original buffer becomes detached).
- **Gotchas (`DataCloneError` and silent loss)**:
  - Throws `DataCloneError` on functions, DOM nodes, `Symbol` values, and proxies.
  - **Prototypes are stripped**: class instances become plain objects (`Object.prototype`), losing methods and private fields.
  - **Property descriptors are flattened**: getters/setters are evaluated into plain data properties; non-enumerable or read-only descriptors are lost.
  - **Hot-path cost**: structured cloning large object graphs still allocates heavily; for numeric/binary data in workers, prefer transferring `ArrayBuffer` or sharing a `SharedArrayBuffer`.

---

## 2. Copying Array Methods (ES2023)

Avoid accidental in-place mutation of shared state by using copying array methods (ECMA-262 ES2023, Baseline widely available):

- `arr.toSorted(compareFn)` — returns a new sorted array without mutating `arr`.
- `arr.toReversed()` — returns a reversed copy.
- `arr.toSpliced(start, deleteCount, ...items)` — returns a spliced copy.
- `arr.with(index, value)` — returns a copy with a single element replaced (supports negative indices).
- `arr.findLast(predicate)` / `arr.findLastIndex(predicate)` — scans from the end without reversing or copying the array.

**Performance trade-off**: copying methods allocate a new array of length `N`. Use them in UI/state layers for predictable immutability; on tight computational hot paths, encapsulate in-place mutation inside a local scope.

---

## 3. Grouping Collections: `Object.groupBy()` and `Map.groupBy()` (ES2024)

Replace manual `reduce()` accumulators with native grouping (ECMA-262 ES2024, Baseline newly available):

```javascript
const byStatus = Object.groupBy(tasks, (task) => task.status);
// Returns a null-prototype object (Object.create(null)) — safe against prototype key collisions.

const byOwner = Map.groupBy(tasks, (task) => task.ownerRef);
// Use Map.groupBy when keys are objects, numbers, or arbitrary non-string values.
```

---

## 4. Deferred Promises: `Promise.withResolvers()` (ES2024)

Creates a `{ promise, resolve, reject }` triple without awkward outer `let` bindings inside `new Promise(...)` (ECMA-262 ES2024, Baseline newly available):

```javascript
const { promise, resolve, reject } = Promise.withResolvers();
```

Useful when bridging event-based APIs, streams, or request queues into async/await flows.

---

## 5. Declarative Cancellation: `AbortSignal.timeout()` and `AbortSignal.any()`

- `AbortSignal.timeout(ms)` creates a self-cleaning signal that aborts with `TimeoutError` after `ms` milliseconds — no manual `setTimeout` / `clearTimeout` cleanup required.
- `AbortSignal.any([signalA, signalB])` composes multiple cancellation sources (for example, component unmount + request timeout) into a single signal without leaking listeners:

```javascript
const signal = AbortSignal.any([
  controller.signal,
  AbortSignal.timeout(5_000),
]);
const response = await fetch(url, { signal });
```

Both are part of the WHATWG DOM Standard (Baseline newly available; check target runtime versions if supporting older browsers).

---

## 6. Error Chaining with `{ cause }` (ES2022)

Preserve root-cause context across async boundaries without concatenating stack strings (ECMA-262 ES2022, Baseline widely available):

```javascript
try {
  return await fetchProfile(id);
} catch (err) {
  throw new Error(`Failed to load profile ${id}`, { cause: err });
}
```

Inspect `err.cause` in structured loggers and error reporters to retain the original error type and stack trace.

---

## 7. URL Parsing and Query Parameters: `URLSearchParams`

Prefer `URL` and `URLSearchParams` over regex or string concatenation for query strings (WHATWG URL Standard, Baseline widely available):

- `URLSearchParams` automatically percent-encodes keys and values and supports repeated keys (`getAll()`, `append()`).
- Use `URL.canParse(input, base)` or `URL.parse(input, base)` (returns `null` instead of throwing) when validating untrusted URLs without `try`/`catch` overhead.

---

## 8. Streaming UTF-8 Decoding: `TextDecoder`

Never decode chunked binary streams with isolated `new TextDecoder().decode(chunk)` calls — a multi-byte UTF-8 sequence split across chunk boundaries will corrupt into replacement characters (`U+FFFD`).

```javascript
const decoder = new TextDecoder("utf-8", { fatal: false });
let output = "";
for await (const chunk of response.body) {
  output += decoder.decode(chunk, { stream: true });
}
output += decoder.decode(); // Flush any buffered trailing bytes
```

---

## 9. Atomic DOM Replacement: `replaceChildren()`

Use `container.replaceChildren(...nodes)` (WHATWG DOM Standard, Baseline widely available) instead of `container.innerHTML = ""` followed by `appendChild()`:

- Avoids invoking the HTML parser and avoids exposing an XSS sink.
- Clears and inserts in a single DOM mutation.
- Calling `container.replaceChildren()` with no arguments is the cleanest way to empty an element.

---

## 10. Modern Date and Time: `Temporal` and `Intl.DurationFormat`

`Date` is mutable, zero-indexed on months, and conflates instants with local civil time. The TC39 `Temporal` API replaces it with immutable, explicit types:

- `Temporal.Instant` — an exact point in UTC time (epoch nanoseconds), no calendar or timezone.
- `Temporal.ZonedDateTime` — an exact instant bound to an IANA timezone and calendar (handles DST transitions safely).
- `Temporal.PlainDate` / `PlainTime` / `PlainDateTime` — wall-clock calendar values with no timezone (birthdays, recurring schedules).
- `Temporal.Duration` — exact calendar and clock durations (`{ days: 3, hours: 4 }`), formatable for users via `new Intl.DurationFormat(locale, { style: "short" }).format(duration)`.

**Support caveat (`resolved 2026-12-15`)**: `Intl.DurationFormat` is Baseline newly available across modern browsers; `Temporal` is shipping progressively across engines (verify browser-compat-data before dropping a polyfill such as `temporal-polyfill` in production bundles).

---

## Version Sources

- **ECMA-262 (ES2022–ES2024)** (`resolved 2026-12-15`) — https://tc39.es/ecma262/
- **WHATWG DOM & URL Standards** (`resolved 2026-12-15`) — https://dom.spec.whatwg.org/ and https://url.spec.whatwg.org/
- **TC39 Temporal Proposal & MDN Web Docs** (`resolved 2026-12-15`) — https://tc39.es/proposal-temporal/docs/ and https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Temporal

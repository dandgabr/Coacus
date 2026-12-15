# Browser Built-in AI and WebMCP Reference

> **Early Preview / Desktop-Only Volatility Gate (`resolved 2026-12-15`)**: Browser-native Built-in AI APIs (W3C WebML CG / Chromium) and WebMCP (`document.modelContext`) are **early preview / experimental** specifications. Signatures, namespaces, availability semantics, and browser support are actively changing, and on-device model execution is constrained primarily to capable desktop devices with sufficient storage and GPU/RAM. **Never** treat these APIs as Baseline, **always** feature-detect, and **always** ship a server-side or progressive fallback.

For the mandatory security threat models before enabling either surface in production, see [ai-agentic-security](../../../../security/ai/ai-agentic-security/SKILL.md) (WebMCP) and [ai-llm-slm-security](../../../../security/ai/ai-llm-slm-security/SKILL.md) (On-Device / Browser Built-in AI).

---

## 1. On-Device Built-in AI APIs

Browser-managed local inference exposes task-specific and general-purpose constructors (`LanguageModel`, `Summarizer`, `Translator`, `LanguageDetector`) backed by a browser-downloaded model (zero per-token API billing, offline capability, local data processing).

### 1.1 Unified Lifecycle (`availability()` → `create()`)

Modern Built-in AI APIs use top-level constructors rather than legacy `window.ai.*` namespaces:

```javascript
if (!("LanguageModel" in self)) {
  return runServerFallback(input);
}

const status = await LanguageModel.availability();
// Typical states: "unavailable" | "downloadable" | "downloading" | "available"
if (status === "unavailable") {
  return runServerFallback(input);
}
```

- **User gesture requirement**: when `availability()` returns `"downloadable"`, triggering the first model download requires active transient user activation (`navigator.userActivation.isActive`, e.g., inside a click handler).
- **Download progress UX**: pass a `monitor` callback to `create()` to surface `downloadprogress` events so users can see download state and cancel cleanly:

```javascript
const session = await LanguageModel.create({
  initialPrompts: [{ role: "system", content: "Summarize concisely in plain text." }],
  monitor(m) {
    m.addEventListener("downloadprogress", (e) => {
      updateProgressBar(e.loaded); // 0..1 normalized progress
    });
  },
});
```

### 1.2 Session Lifecycle: `clone()` and `destroy()`

- **`clone()`**: fork a pre-warmed session (with system prompt / few-shot prefix already evaluated) into independent per-request sessions without re-running prefill or mutating shared conversation state.
- **`destroy()`**: explicitly release GPU/VRAM and native session resources on component unmount, route navigation, or task completion — never rely solely on garbage collection.

### 1.3 Structured Output: `responseConstraint`

Constrain local model output to valid JSON by passing a JSON Schema via `responseConstraint`:

```javascript
const schema = {
  type: "object",
  properties: { sentiment: { enum: ["positive", "neutral", "negative"] } },
  required: ["sentiment"],
  additionalProperties: false,
};
const raw = await session.prompt(userText, { responseConstraint: schema });
const parsed = JSON.parse(raw);
```

Always validate parsed output against your application schema; never treat constrained decoding as an authorization boundary.

### 1.4 Mandatory Fallback and Privacy Boundary

- Every Built-in AI feature MUST implement a fallback path (server-side model, deterministic heuristic, or graceful feature hide) for unsupported browsers, mobile devices, and low-resource hardware.
- **Privacy invariant**: if an application advertises "on-device / private" processing, **never** silently fall back to a remote cloud API without explicit user consent and UI disclosure (see [ai-llm-slm-security](../../../../security/ai/ai-llm-slm-security/SKILL.md)).

---

## 2. WebMCP (Browser-Native Client-Side Tools)

WebMCP exposes structured application actions from a web page to browser-integrated or external AI agents via `document.modelContext` (imperative) or annotated HTML forms (declarative), replacing brittle DOM scraping.

### 2.1 Imperative Registration and `AbortSignal` Cleanup

Register tools when the relevant view/component mounts and automatically unregister them on unmount using an `AbortController` signal:

```javascript
const controller = new AbortController();

if ("modelContext" in document && typeof document.modelContext.registerTool === "function") {
  document.modelContext.registerTool(
    {
      name: "search_catalog",
      description: "Search products by keyword and optional category.",
      inputSchema: {
        type: "object",
        properties: {
          query: { type: "string", minLength: 1, maxLength: 120 },
          category: { type: "string" },
        },
        required: ["query"],
      },
      annotations: { readOnlyHint: true },
      async execute(args) {
        // Always validate args independently of the schema/model
        return runValidatedCatalogSearch(args);
      },
    },
    { signal: controller.signal },
  );
}

// On route change or component unmount:
controller.abort();
```

### 2.2 Declarative Registration (`<form toolname>`)

Simple read or draft-entry forms can be exposed declaratively via HTML attributes (`toolname`, `tooldescription`) so the browser synthesizes the tool schema from native form controls (`<input>`, `<select>`, labels, and constraints).

- **Safety rule**: never enable auto-submission (`toolautosubmit`) on destructive, financial, or irreversible actions — require explicit user review and confirmation.

### 2.3 Readiness Coordination (`waitForToolsUntil`)

In Single Page Applications (SPAs), tool registration often happens asynchronously after hydration or route data loading. Coordinate with `waitForToolsUntil` (or equivalent readiness promise in the draft spec) so agents do not observe an incomplete tool registry before the view finishes mounting.

---

## 3. Security Cross-References

- **WebMCP threat model** (ambient authenticated session lethal trifecta, non-enforcing hints, `execute()` validation, iframe trust boundaries, banning `annotations.debugging: true` in production): [ai-agentic-security](../../../../security/ai/ai-agentic-security/SKILL.md).
- **On-device AI threat model** (streaming chunk-split XSS, silent cloud fallback privacy regression, `localStorage` PII exposure, `Permissions-Policy` iframe gating): [ai-llm-slm-security](../../../../security/ai/ai-llm-slm-security/SKILL.md).

---

## Version Sources

- **W3C WebML CG — Prompt API, Summarization, Translation, Language Detection Explainers** (`resolved 2026-12-15`) — https://github.com/webmachinelearning/prompt-api and https://github.com/webmachinelearning/writing-assistance-apis
- **WebMCP Specification / Incubation** (`resolved 2026-12-15`) — https://github.com/webmachinelearning/webmcp

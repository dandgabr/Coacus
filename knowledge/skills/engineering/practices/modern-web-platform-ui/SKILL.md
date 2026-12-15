---
name: modern-web-platform-ui
description: >
  Guides modern web platform UI implementation using native CSS architecture (@layer, @scope,
  :has(), container queries), CSS Anchor Positioning, native overlays (<dialog closedby>,
  popover, Invoker Commands, Interest Invokers), modern HTML form controls, Web Components,
  and browser typography. Activates when building or refactoring web UI with native platform
  primitives, replacing JavaScript positioning or modal libraries, or integrating native HTML/CSS
  features inside React, Vue, or TypeScript applications.
---

# Modern Web Platform UI

> **Sibling Disambiguation — Load the Right Skill:**
> - **Visual direction, aesthetic polish, heuristic critique, and rendered QA** → `ui-design-craftsmanship`
> - **High-level application shell and layout taxonomy** → `ui-app-layout-architectures`
> - **View Transitions, shared-element morphs, and layout animation choreography** → `ui-state-layout-transitions`
> - **General frontend architecture, component engineering, and accessibility workflow** → `frontend-developer`
> - **This skill (`modern-web-platform-ui`)** → Native CSS/HTML/DOM platform primitives, cascade architecture, native overlays, modern form controls, Web Components, and framework interop traps.

> **Version & Support Anchor (`resolved 2026-12-15`):** Grounded in W3C CSS Working Group drafts/recommendations (`https://www.w3.org/TR/`), WHATWG HTML Living Standard (`https://html.spec.whatwg.org/`), and MDN Web Docs (`https://developer.mozilla.org/`). Features marked **experimental/limited support** require progressive enhancement or feature detection (`@supports` / `CSS.supports()` / `'prop' in HTMLElement.prototype`).

---

## 1. Modern CSS Architecture

Structure stylesheets with explicit cascade boundaries instead of specificity wars.

### Cascade Layers (`@layer`)

Declare layer order once at the entry stylesheet. Unlayered styles always beat layered styles regardless of selector specificity.

```css
/* ✅ CORRECT — explicit layer order at stylesheet entry */
@layer reset, tokens, base, components, utilities;

@layer base {
  a { color: var(--color-link); }
}
@layer utilities {
  .text-muted { color: var(--color-muted); } /* wins over base even with equal specificity */
}
```

```css
/* ❌ BROKEN — unlayered reset overrides every @layer rule */
* { margin: 0; padding: 0; }
@layer components {
  .card { padding: 1.5rem; } /* overridden by unlayered * if matching property */
}
```

### Scoped Styles (`@scope`), `:where()`, `:is()`, `:has()`, and Native Nesting

- **`@scope (.card) to (.card-content)`** (donut scoping): isolates component rules without leaking into nested slots.
- **`:where(...)`**: contributes **zero specificity** — use in resets and base component defaults so overrides never need `!important`.
- **`:is(...)`**: takes the highest specificity in its argument list and forgives invalid selectors in the list.
- **`:has(...)`**: parent/sibling relational selector for state-driven layout (e.g., `.field:has(:user-invalid)`). Avoid deeply nested `:has()` on high-frequency DOM subtrees.
- **Native CSS nesting**: use `&` explicitly for compound selectors (`&.is-open`); note that nested rules take the specificity of `:is(parent)` around the parent selector.
- **Logical properties**: default to `inline-size`, `block-size`, `margin-inline`, `padding-block`, `inset-inline-start` so RTL and vertical writing modes work without forked stylesheets.

### Container Queries (Size, Style, and Scroll-State)

| Query Type | Syntax | Purpose | Support Note |
|---|---|---|---|
| **Size** | `@container (inline-size >= 36rem)` | Component-level responsive layout | Broadly supported (MDN, resolved 2026-12-15) |
| **Style** | `@container style(--variant: compact)` | Toggle layout variants from custom properties | Chromium/Safari; guard fallbacks for non-supporting engines |
| **Scroll-state** | `@container scroll-state(stuck: top)` | Style sticky headers or snapped carousel items without JS `IntersectionObserver` | Experimental/limited support — progressive enhancement only |

Always establish containment (`container-type: inline-size; container-name: card;`) on a wrapper element; a container cannot query itself.

---

## 2. Layout Decision Tree

Choose the simplest native layout primitive that satisfies the geometry:

1. **Single axis (row or column, content-driven wrapping)** → Flexbox (`display: flex`).
2. **Two-dimensional tracks or strict alignment across columns/rows** → CSS Grid (`display: grid`).
3. **Nested cards whose internal header/body/footer must align with sibling cards** → `grid-template-rows: subgrid` on the child (`grid-row: span 3`).
4. **Floating UI tethered to a trigger (tooltips, menus, popovers, comboboxes)** → **CSS Anchor Positioning** (`anchor-name`, `position-anchor`, `position-area`, `position-try-fallbacks`) instead of JavaScript positioning libraries.

See [references/anchor-positioning-and-overlays.md](references/anchor-positioning-and-overlays.md) for full `position-area` / `position-try-fallbacks` recipes and collision-flip patterns.

---

## 3. Native Overlays, Invokers, and Top-Layer Primitives

Prefer browser-managed top-layer elements over custom `z-index` portals and manual Escape/focus-trap listeners:

- **Modal dialogs**: `<dialog>` opened with `dialog.showModal()`. Use `closedby="any"` (light-dismiss on backdrop click + Escape), `closedby="closerequest"` (Escape only), or `closedby="none"` (explicit action required). Note: `closedby` has growing support; keep a lightweight backdrop click fallback where older browsers must be supported.
- **Non-modal popovers**: `popover="auto"` (light-dismiss, auto-closes sibling popovers), `popover="manual"` (explicit close), or `popover="hint"` (tooltip layer that does not close `auto` popovers; experimental/limited support).
- **Invoker Commands (`command` / `commandfor`)**: declarative button triggers (`<button commandfor="my-dialog" command="show-modal">`) that wire `<dialog>` and `popover` without inline JS glue (progressive enhancement; check `'commandForElement' in HTMLButtonElement.prototype`).
- **Interest Invokers (`interestfor`)**: declarative hover/focus trigger for rich tooltips and hover cards with built-in show/hide delays (experimental/limited support; never hide critical actions exclusively behind hover).

### Entry/Exit Animation Pitfall

```css
/* ❌ BROKEN — display: none prevents transitions on popover/dialog */
[popover] {
  opacity: 0;
  transition: opacity 200ms ease;
}
[popover]:popover-open { opacity: 1; }

/* ✅ CORRECT — allow-discrete + @starting-style for top-layer entry/exit */
[popover] {
  opacity: 0;
  transition: opacity 200ms ease, display 200ms allow-discrete, overlay 200ms allow-discrete;
}
[popover]:popover-open {
  opacity: 1;
  @starting-style {
    opacity: 0;
  }
}
```

---

## 4. Framework Adaptation Rules (React, Vue, TypeScript, SSR)

Native HTML/CSS primitives interact subtly with framework runtimes and scoped compilers:

1. **Unique `anchor-name` per component instance**: hardcoding `anchor-name: --menu-btn` collides when two menus render on the same page. Generate a unique dashed ident per instance (e.g., React `useId()` sanitized to `--anchor-${id.replace(/:/g, '')}`, or CSS `anchor-scope: --menu-btn` on a common ancestor).
2. **Unscoped `@starting-style` and `::picker(select)`**: Vue `<style scoped>` and CSS Modules hash class selectors, which can break top-layer pseudo-elements (`::backdrop`, `::picker(select)`) or `@starting-style` specificity. Place top-layer and `@starting-style` rules in unscoped or `:global(...)` blocks.
3. **TypeScript JSX/DOM attribute typing**: newer HTML attributes (`closedby`, `command`, `commandfor`, `interestfor`, `popover="hint"`) may not yet exist in older `@types/react` or `lib.dom.d.ts`. Extend JSX intrinsic attributes via module augmentation rather than sprinkling `@ts-ignore`.
4. **SSR and hydration safety**: never invoke `showModal()`, `showPopover()`, or `CSS.supports()` during server rendering or module initialization; guard inside client effects (`useEffect` / `onMounted`).
5. **Declarative Shadow DOM vs. client hydration**: when emitting `<template shadowrootmode="open">` from SSR, ensure the client framework does not strip or re-insert the host's `<template>` child during hydration.

---

## 5. Deep References

Load the matching reference before implementing detailed controls, components, or typography:

- [references/anchor-positioning-and-overlays.md](references/anchor-positioning-and-overlays.md) — CSS Anchor Positioning (`position-area`, `position-try-fallbacks`, `anchor-scope`), `<dialog closedby>`, `popover`, Invoker Commands, and Interest Invokers.
- [references/modern-forms-and-controls.md](references/modern-forms-and-controls.md) — `:user-invalid` + ARIA sync, `autocomplete` token matrices, customizable `<select>` (`appearance: base-select`), `field-sizing: content`, `<input type="checkbox" switch>`, WebOTP, and IME-safe Enter handling.
- [references/web-components.md](references/web-components.md) — Custom Elements lifecycle, Shadow DOM styling (`::part`, adoptedStyleSheets), Declarative Shadow DOM SSR, and Form-Associated Custom Elements (`ElementInternals`).
- [references/browser-ui-and-typography.md](references/browser-ui-and-typography.md) — `text-box` trim, `text-wrap: balance/pretty`, `scrollbar-gutter`, `safe-area-inset-*`, and PWA manifest `id` / install affordances.

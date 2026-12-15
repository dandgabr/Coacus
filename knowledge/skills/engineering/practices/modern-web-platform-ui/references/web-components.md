# Web Components, Shadow DOM, and ElementInternals

> **Sources (`resolved 2026-12-15`):** WHATWG HTML Living Standard — Custom Elements (`https://html.spec.whatwg.org/multipage/custom-elements.html`), W3C CSS Shadow Parts (`https://www.w3.org/TR/css-shadow-parts-1/`), MDN Web Components (`https://developer.mozilla.org/en-US/docs/Web/API/Web_components`).

## 1. Custom Element Lifecycle Hygiene

- Tag names MUST contain a hyphen (`<ui-badge>`, never `<badge>`).
- Never read attributes, children, or perform side effects inside `constructor()` — the element may be created via `document.createElement()` before attributes are set. Do DOM setup in `connectedCallback()` and clean up listeners/observers in `disconnectedCallback()`.
- Guard `customElements.define()` against duplicate registration in HMR or micro-frontend environments:
  ```js
  if (!customElements.get('ui-badge')) {
    customElements.define('ui-badge', UiBadge);
  }
  ```

---

## 2. Shadow DOM Styling and `adoptedStyleSheets`

Share a single `CSSStyleSheet` across all instances of a component instead of cloning `<style>` tags into every shadow root:

```js
const sheet = new CSSStyleSheet();
sheet.replaceSync(`
  :host { display: inline-flex; }
  :host([hidden]) { display: none; }
  button { font: inherit; }
`);

class UiChip extends HTMLElement {
  constructor() {
    super();
    const shadow = this.attachShadow({ mode: 'open' });
    shadow.adoptedStyleSheets = [sheet];
  }
}
```

- **Always include `:host([hidden]) { display: none; }`**: an explicit `:host { display: flex; }` overrides the browser's UA `[hidden]` rule unless you re-declare it.
- **Expose controlled styling hooks**: use CSS custom properties (`--chip-bg`) for tokens and `part="label close-button"` (`ui-chip::part(label)`) for structural styling rather than leaking internal classes.

---

## 3. Declarative Shadow DOM (SSR)

Render Shadow DOM in initial HTML without waiting for JavaScript using `<template shadowrootmode="open">`:

```html
<ui-card>
  <template shadowrootmode="open">
    <style>
      :host { display: block; border: 1px solid var(--border); padding: 1rem; }
    </style>
    <slot name="header"></slot>
    <slot></slot>
  </template>
  <h2 slot="header">Server-rendered title</h2>
  <p>Visible before JS executes.</p>
</ui-card>
```

**Hydration pitfall:** when upgrading an element that already has a declarative shadow root, check `this.shadowRoot` before calling `this.attachShadow()`:

```js
// ❌ BROKEN — throws NotSupportedError on SSR'd Declarative Shadow DOM
constructor() {
  super();
  this.attachShadow({ mode: 'open' });
}

// ✅ CORRECT — reuse existing declarative shadow root if present
constructor() {
  super();
  const shadow = this.shadowRoot ?? this.attachShadow({ mode: 'open' });
}
```

---

## 4. Form-Associated Custom Elements (`ElementInternals`)

Native `<form>` submission, reset, disabled state, and Constraint Validation work natively on custom elements when `static formAssociated = true`:

```js
class RatingInput extends HTMLElement {
  static formAssociated = true;

  constructor() {
    super();
    this._internals = this.attachInternals();
    this._value = '';
  }

  set value(v) {
    this._value = String(v);
    this._internals.setFormValue(this._value);
    if (!this._value && this.hasAttribute('required')) {
      this._internals.setValidity(
        { valueMissing: true },
        'Please choose a rating.',
        this.shadowRoot?.querySelector('button')
      );
    } else {
      this._internals.setValidity({});
    }
  }

  formResetCallback() {
    this.value = '';
  }

  formDisabledCallback(disabled) {
    this.toggleAttribute('aria-disabled', disabled);
  }
}
```

**Anchor element rule:** always pass the third argument (`anchor` focusable element inside Shadow DOM) to `setValidity()` so browser validation bubbles point to the right control and focus works on submit.

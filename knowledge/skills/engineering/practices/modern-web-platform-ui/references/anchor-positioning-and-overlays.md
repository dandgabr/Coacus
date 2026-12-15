# Anchor Positioning and Native Overlays

> **Sources (`resolved 2026-12-15`):** W3C CSS Anchor Positioning (`https://www.w3.org/TR/css-anchor-position-1/`), WHATWG HTML Living Standard — Popover API & `<dialog>` (`https://html.spec.whatwg.org/multipage/popover.html`, `https://html.spec.whatwg.org/multipage/interactive-elements.html#the-dialog-element`), MDN Web Docs (`https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_anchor_positioning`).

## 1. CSS Anchor Positioning

CSS Anchor Positioning tethers a positioned element (typically in the top layer via `popover`) to a trigger element without JavaScript scroll/resize listeners.

### Core Pattern with Automatic Flip Fallbacks

```css
.menu-wrapper {
  /* Scope --trigger so multiple menus on the same page never collide */
  anchor-scope: --trigger;
}

.menu-trigger {
  anchor-name: --trigger;
}

.menu-popover {
  position: fixed;
  position-anchor: --trigger;
  /* Preferred placement: below trigger, left-aligned */
  position-area: block-end span-inline-end;
  margin-block-start: 0.25rem;
  /* Flip vertically, then horizontally if overflowing the viewport */
  position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;
}
```

### Course-Correction Delta

```css
/* ❌ BROKEN — missing position: fixed/absolute or colliding global anchor-name */
.btn { anchor-name: --tip; }
.tip { position-anchor: --tip; top: anchor(bottom); } /* fails if not positioned; collides across list items */

/* ✅ CORRECT — scoped anchor-name (or unique inline --anchor-id) + positioned element */
.item { anchor-scope: --tip; }
.btn { anchor-name: --tip; }
.tip {
  position: fixed;
  position-anchor: --tip;
  position-area: block-start center;
  position-try-fallbacks: flip-block;
}
```

### Progressive Enhancement Fallback

CSS Anchor Positioning is still rolling out across all browser engines. Guard anchor-dependent positioning with `@supports (anchor-name: --a)` and fall back to centered viewport positioning (for dialogs/menus) or a lightweight JS positioning utility only when `@supports` is false.

---

## 2. Native `<dialog>` and `closedby`

Use `<dialog>` with `showModal()` for modal interactions — the browser automatically provides top-layer rendering, `::backdrop`, inert background handling, and focus restoration on close.

```html
<dialog id="confirm-dialog" closedby="any" aria-labelledby="dialog-title">
  <h2 id="dialog-title">Delete project?</h2>
  <p>This action cannot be undone.</p>
  <form method="dialog">
    <button value="cancel">Cancel</button>
    <button value="confirm">Delete</button>
  </form>
</dialog>
```

| `closedby` value | Backdrop click | `Escape` key | Typical use |
|---|---|---|---|
| `any` | Closes | Closes | Non-destructive previews, settings panels |
| `closerequest` | Ignored | Closes | Standard dialogs with form inputs |
| `none` | Ignored | Ignored | Destructive confirmations or mandatory flows |

**Fallback for browsers without `closedby`:** listen on `dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close('cancel'); })` and ensure inner content wraps in a container element with padding inside the container (not on `<dialog>` itself) so clicks inside the box do not hit `dialog`.

---

## 3. Popover API (`auto`, `manual`, `hint`)

```html
<!-- Trigger + auto light-dismiss popover (zero JS required) -->
<button popovertarget="profile-menu" popovertargetaction="toggle">Account</button>
<nav id="profile-menu" popover="auto">
  <a href="/settings">Settings</a>
  <button type="button">Sign out</button>
</nav>
```

- **`popover="auto"`**: light-dismisses on outside click or `Escape`, and closes other open `auto` popovers unless nested as an ancestor.
- **`popover="manual"`**: does not light-dismiss; use for persistent toasts or floating toolbars with an explicit close button.
- **`popover="hint"`** (experimental/limited support): designed for tooltips so opening a tooltip does not dismiss an open `popover="auto"` menu.

---

## 4. Invoker Commands (`command` / `commandfor`)

Invoker Commands generalize `popovertarget` to `<dialog>` and custom element commands declaratively:

```html
<button type="button" commandfor="confirm-dialog" command="show-modal">
  Delete project
</button>

<!-- Custom command (must start with --) -->
<button type="button" commandfor="media-player" command="--toggle-mute">
  Mute
</button>
```

```js
// Listening for a custom command
mediaPlayer.addEventListener('command', (event) => {
  if (event.command === '--toggle-mute') {
    mediaPlayer.muted = !mediaPlayer.muted;
  }
});
```

**Feature detection:** check `'commandForElement' in HTMLButtonElement.prototype` before relying solely on `command`/`commandfor`; attach a click listener fallback when unsupported.

---

## 5. Interest Invokers (`interestfor`)

Interest Invokers (experimental/limited support) provide declarative hover/focus disclosure for tooltips and preview cards with accessible delay timing (`interest-delay-start`, `interest-delay-end`):

```html
<a href="/users/ada" interestfor="ada-card">Ada Lovelace</a>
<div id="ada-card" popover="hint">
  <p>Mathematician and computing pioneer.</p>
</div>
```

**Accessibility rule:** never place interactive controls or essential information exclusively inside an `interestfor` hover card without a keyboard- and touch-accessible path.

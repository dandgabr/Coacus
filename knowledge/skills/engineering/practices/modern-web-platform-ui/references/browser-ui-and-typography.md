# Browser UI, Typography, and PWA Primitives

> **Sources (`resolved 2026-12-15`):** W3C CSS Inline Layout Level 3 (`https://www.w3.org/TR/css-inline-3/#text-box-trim`), W3C CSS Text Level 4 (`https://www.w3.org/TR/css-text-4/#text-wrap-style`), W3C CSS Overflow Level 3 (`https://www.w3.org/TR/css-overflow-3/#scrollbar-gutter-property`), W3C Web App Manifest (`https://www.w3.org/TR/appmanifest/`), MDN Web Docs (`https://developer.mozilla.org/`).

## 1. Optical Alignment with `text-box`

Font metrics include half-leading above cap-height and below baseline, making buttons and badges look vertically off-center. Use `text-box` (shorthand for `text-box-trim` and `text-box-edge`) for optical centering without magic negative margins:

```css
.badge,
.button-label {
  text-box: trim-both cap alphabetic;
}
```

Support is expanding across modern engines; it degrades harmlessly to standard line-box metrics in unsupported browsers.

---

## 2. Typographic Wrapping (`text-wrap: balance` and `pretty`)

- **`text-wrap: balance`**: equalizes line lengths across headings and short callouts (typically capped by browsers at ~4–6 lines to avoid layout cost).
- **`text-wrap: pretty`**: avoids orphans (single trailing words on the final line) in body paragraphs.

```css
h1, h2, h3, blockquote { text-wrap: balance; }
p, li { text-wrap: pretty; }
```

Never apply `text-wrap: balance` to long body copy — browsers either ignore it past their line cap or spend unnecessary layout work.

---

## 3. Scrollbar Stability and Viewport Safe Areas

### Prevent Layout Shift When Scrollbars Appear

```css
/* Reserve scrollbar gutter so opening a modal or expanding content never shifts page width */
html {
  scrollbar-gutter: stable;
}
```

### Safe-Area Insets for Notches and Dynamic Toolbars

When using `viewport-fit=cover` in `<meta name="viewport">`, pad fixed headers, bottom navigation bars, and floating action buttons with `env(safe-area-inset-*)`:

```css
.bottom-nav {
  padding-block-end: calc(0.75rem + env(safe-area-inset-bottom, 0px));
  padding-inline: max(1rem, env(safe-area-inset-left, 0px)) max(1rem, env(safe-area-inset-right, 0px));
}
```

Use dynamic viewport units (`100dvh`) instead of `100vh` for full-height drawers and app shells on mobile browsers so collapsible address bars do not clip bottom controls.

---

## 4. PWA Identity and Install Affordances

### Always Pin Manifest `id`

```json
{
  "id": "/app/",
  "name": "Example Studio",
  "short_name": "Studio",
  "start_url": "/app/?source=pwa",
  "display": "standalone"
}
```

```
❌ BROKEN — omitting "id" ties app identity to "start_url"; changing query params breaks installed-app identity
✅ CORRECT — set a stable, path-based "id" independent of start_url query parameters
```

### Install Affordances

- **Established progressive enhancement**: capture `beforeinstallprompt` (Chromium) and surface a user-triggered install button that calls `promptEvent.prompt()`; never spam modals on initial page load.
- **Emerging APIs (`navigator.install()` / `<install>` element)**: experimental/limited support — always feature-detect (`typeof navigator.install === 'function'`) and keep standard manifest metadata + `beforeinstallprompt` as the primary path.

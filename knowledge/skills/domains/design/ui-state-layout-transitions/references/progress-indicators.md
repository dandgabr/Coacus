# Progress Indicators

Recipes for showing how far a task has gone: a download, an import, a multi-step job. A skeleton tells the reader what layout is coming; a progress indicator tells them how much work remains. Use a determinate indicator whenever the task can report a fraction (bytes, items, steps). Use an indeterminate one only when it cannot. A styled interface should draw progress the way its era or medium did; the vocabulary table at the end maps each style to its idiom.

---

## Choosing the Indicator

| Situation | Indicator |
|---|---|
| The task reports a fraction | Determinate bar, gauge or ring with a visible value |
| The task has a known number of discrete steps | Stepper, chunked cells or chapter dots, one per step |
| The duration is unknown and nothing is measurable | Indeterminate indicator (spinner, moving dots, barber pole) |
| Content layout is known and data is in flight | Skeleton; see [Skeletons and Shimmer](reveal-collapse-loading.md#skeletons-and-shimmer) |

A style that vetoes decorative loading (skeletons, shimmer, eased transitions) can still show honest progress: a determinate value that changes only when the task reports progress is information, not ornament.

---

## Accessible Contract

```html
<section aria-busy="true" aria-labelledby="import-h">
  <h2 id="import-h">Import</h2>
  <p role="status" id="import-status">Fetching collection records…</p>
  <div class="progress" role="progressbar" aria-label="Import"
       aria-valuemin="0" aria-valuemax="100" aria-valuenow="47"
       aria-valuetext="47%, 865 of 1840 KB" style="--p: .47">
    <span class="progress__value" aria-hidden="true">47%</span>
    <span class="progress__track" aria-hidden="true"><span class="progress__fill"></span></span>
  </div>
</section>
```

- Prefer native `<progress value="47" max="100">` when its rendering can be styled enough for the context. Otherwise use `role="progressbar"` with `aria-valuemin`, `aria-valuemax`, `aria-valuenow` and an accessible name. Omit `aria-valuenow` for an indeterminate indicator.
- Add `aria-valuetext` when the unit matters (bytes, files, steps). Mark the decorative drawing (cells, glyph lines, needles, SVG waves) `aria-hidden="true"`; the progressbar carries the value.
- Do not announce every tick. Announce the start and the result through the `role="status"` text (WCAG 4.1.3), then set `aria-busy="false"` on the region.
- Expose one number, `--p` from 0 to 1, as the single source for every rendering. Size fills with logical properties (`inset-inline-start`, `inline-size: calc(var(--p) * 100%)`) so the bar grows from the reading start in right-to-left layouts.

---

## Driving the Value

- **The task drives the value, not an animation.** Update `--p` and `aria-valuenow` from progress events. Never fake progress with a CSS animation that reaches 100% on its own.
- **Real transfers move unevenly.** When a demonstration has to simulate progress, use irregular increments with stalls (for example `4, 7, 2, 0, 0, 9…` every 150 ms) rather than a constant rate. A perfectly linear bar reads as a placeholder.
- **Completion ends the flow.** The success state follows the event that reports 100%, not a fixed timer. A timer either cuts the bar off midway or leaves a full bar waiting.
- **Pause, effects off and reduced motion.** Decorative motion (stripes, glints, spinners, moving dots) runs only while effects are active and stops under `prefers-reduced-motion: reduce` or a user pause control (WCAG 2.2.2 for loops longer than 5 seconds). The value is information: for a real task, keep updating it under reduced motion without interpolated travel. A simulation with no real task holds a static value.
- **Stepped motion for stepped styles.** Mechanical, terminal and pixel styles change in discrete jumps: `steps()` timing or no transition at all. Smooth easing belongs to product UI dialects.

---

## Rendering Archetypes

### Chunked cells

The Windows 95 to XP common progress control drew its fill as a row of separate blocks, and Windows Installer exposes the same choice as the `Progress95` attribute: a series of small rectangles instead of one continuous bar.

```css
.cells { display: grid; grid-template-columns: repeat(var(--cells), minmax(0, 1fr)); gap: 2px; }
.cells > i { aspect-ratio: 1; background: transparent; }
.cells > i[data-on] { background: var(--accent); }
```

Light `floor(p × cells)` blocks and never draw a partial block. Choose a cell count that fits the narrowest track, and size fixed-width tracks as a multiple of the block plus its gap, so the last block is never clipped.

### Text and ASCII

Terminal progress is made of characters on a monospaced grid. Draw it with real glyphs, never with a CSS bar dressed as text.

```text
⠹ [██████████░░░░░░░░░░░░░░]  42%  773/1840 KB
━━━━━━━━━━━━╺━━━━━━━━━━━━  61% 0:00:03
╔══════════════════════════╗
║████████████░░░░░░░░░░░░░░║  47%
╚══════════════════════════╝
```

The three lines follow, in order, the package-manager bar (apt, pip, curl), the Rich and tqdm line, and a DOS installer frame.

- Spinner frames come from the `cli-spinners` collection: `dots` is `⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏` at an 80 ms interval and `line` is `- \ | /` at 130 ms. Replace the spinner with a final glyph (`✔`, `*`) at 100%.
- Budget the line width. At a 320 px viewport, about 34 monospaced columns fit at 13–14 px, so a bar of 20–24 cells plus the value is the safe maximum. Either compute the column count from the container or allow horizontal scrolling of the glyph line; never let it widen the page.
- Use `white-space: pre` and a monospace stack that contains the block (`█ ░ ▓`), box-drawing (`╔ ═ ║`) and Braille glyphs.

### Continuous fill

A track and a fill sized by `--p`. Era detail lives in the fill: Aqua's glossy candy stripes, the Vista green gel with a travelling glint, a neon gradient with glow, a dithered 1-bit pattern. Animate stripes with `background-position` or a transformed pseudo-element, and only while effects run.

### Gauge, dial and ring

```css
.gauge { background: conic-gradient(from -90deg at 50% 100%, var(--accent) calc(var(--p) * 180deg), var(--track) 0 180deg, transparent 0); }
.needle { transform-origin: 50% 100%; transform: rotate(calc(-90deg + var(--p) * 180deg)); }
```

A semicircular gauge suits pressure and voltage metaphors; a full ring (`conic-gradient` masked to an annulus) suits spatial and dial styles. Mechanical dialects move the needle with `steps()`.

### Wavy linear indicator

Material 3 Expressive adds a wavy linear indicator (`LinearWavyProgressIndicator` in Compose Material 3, marked `@ExperimentalMaterial3ExpressiveApi`): the completed part is a sine wave, the remainder a flat track separated by a gap, ending in a stop dot. The wave flattens near 0 and 100%. On the web, draw it as an SVG path regenerated from `--p`, with `vector-effect: non-scaling-stroke` and round caps.

### Typographic indicator

The number is the indicator: a display-size percentage over a thin rule, or a variable-font axis bound to progress (`font-weight: calc(100 + var(--p) * 800)`). Keep the value on one line (`white-space: nowrap`) so a wrap does not move the layout at every tick.

---

## Glyph and Symbol Coverage

Symbolic cells (runes, hearts, fleurons, moon phases) depend on font coverage. In common system stacks, some Elder Futhark runes render while others fall back to blanks. Use only the glyphs the stack renders (for example `ᚠ ᚢ ᚦ ᚱ ᚷ ᚹ`) or ship a font that covers the range. Check rendered screenshots, not the source text.

---

## Verification

- **Value, not animation name.** Assert that `aria-valuenow` advances while effects run and stays still when paused or with reduced motion. A check for `animation-name` passes even when nothing moves.
- **Reduced motion.** No element inside the indicator has a running animation, and the static state is complete: a value, a filled portion and a label.
- **Overflow.** At 320 px, neither the indicator nor its glyph line widens the page; at desktop widths, it stays inside its container.
- **Every theme and appearance.** Capture the indicator for each style and appearance and inspect the captures; token swaps can turn a visible track invisible (for example a ring on a dark surface).
- **Completion.** The retry or submit flow reaches its success state after the indicator reports 100%.

---

## Style Vocabulary

| Style | Progress idiom |
|---|---|
| Terminal / TUI | `[████░░░░] 47%` bar, Braille spinner, byte counter, blinking cursor |
| Retro computing | DOS box-drawing frame with `█` and `░` and a `\| / - \` spinner |
| Dracula | Rich and tqdm line `━━━╺━━━` in the editor palette |
| Web brutalism | Raw system bar: sunken frame, square chunks, plain byte counter |
| Windows XP | Green Luna chunks in a rounded white trough |
| Vaporwave, weirdcore | Windows 95/2000 bevelled bar of blocks; weirdcore lets it stall |
| Pixel art | Game health bar with stepped pixel corners and hard-edged fill |
| Indie web revival | Small pixel blocks in a ridged download box |
| Cassette futurism | LED segment meter, amber with red at the top end |
| Cyberpunk | Skewed neon segments with a short code label |
| Skeuomorphism (Aqua) | Glossy blue candy-striped bar; the indeterminate form is the barber pole |
| Frutiger Aero | Vista-era green gel with a travelling glint |
| Material You | Wavy linear indicator with a stop dot |
| Metro modern UI | Flat line; indeterminate form is the row of moving dots |
| Linear SaaS, calm quiet UI, Nordic | Thin, quiet bar; Linear adds a small status pie |
| Card-based, bento, micro-interactions, AI-native | Skeleton that matches the final layout, plus a thin bar |
| Swiss minimalism, editorial luxury | Large numeral over a rule; `47 / 100` in italic |
| Steampunk, atompunk | Pressure or voltage gauge with a stepped needle |
| Clockpunk | Escapement wheel advancing in discrete ticks |
| Dieselpunk | Halftone bar with a physical needle marker |
| Biopunk | Gel electrophoresis bands migrating along lanes |
| Lunarpunk | Eight moon phases |
| Dungeon synth, dark fantasy | Runes lighting one by one |
| Bauhaus, De Stijl, constructivism | Primary shapes, Mondrian cells, a diagonal red bar |
| Hand-drawn, zine, collage, risograph | Pencil hatching, xerox marker with tape, torn strip, misregistered inks |

The table gives starting points, not a closed list. When a style skill names its own progress component, that component wins.

---

## Sources

Reviewed 2026-12-14:

- Windows Installer `Progress95` control attribute (verified) — https://learn.microsoft.com/en-us/windows/win32/msi/progress95-control-attribute
- Windows progress bar design guidance (verified) — https://learn.microsoft.com/en-us/windows/win32/uxguide/progress-bars
- Blocked progress bars before Windows Vista (verified, secondary) — https://windhawk.net/mods/classic-progress-bars
- NSProgressIndicator, determinate bar and indeterminate "barber pole" (verified) — https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/ProgIndic/Concepts/AboutProgIndic.html
- Windows Phone ProgressBar guidelines and the moving-dots indeterminate bar (verified) — https://learn.microsoft.com/en-us/previous-versions/windows/apps/hh202917(v=vs.105)
- `cli-spinners` 3.4.0, `dots` and `line` frames and intervals (verified) — https://www.npmjs.com/package/cli-spinners
- `LinearWavyProgressIndicator` API and progress guide (verified; experimental API) — https://developer.android.com/reference/kotlin/androidx/compose/material3/LinearWavyProgressIndicator.composable , https://developer.android.com/develop/ui/compose/components/progress
- WAI-ARIA `progressbar` role (verified) — https://www.w3.org/TR/wai-aria-1.2/#progressbar

# Modern Forms and Native Controls

> **Sources (`resolved 2026-12-15`):** WHATWG HTML Living Standard — Forms (`https://html.spec.whatwg.org/multipage/forms.html`), W3C Selectors Level 4 (`https://www.w3.org/TR/selectors-4/#user-pseudos`), Open UI / CSS Form Control Styling (`https://developer.mozilla.org/en-US/docs/Learn_web_development/Extensions/Forms/Customizable_select`), WebOTP API (`https://wicg.github.io/web-otp/`).

## 1. `:user-invalid` and ARIA Validation Sync

Never style `:invalid` directly — it marks untouched required fields red on initial page load. Use `:user-invalid` / `:user-valid` so validation styles appear only after user interaction or submission.

```css
/* ❌ BROKEN — screams red errors before the user types anything */
input:invalid { border-color: var(--color-danger); }

/* ✅ CORRECT — activates only after interaction or form submission */
input:user-invalid { border-color: var(--color-danger); }
.field:has(:user-invalid) .error-text { display: block; }
```

**ARIA synchronization:** CSS `:user-invalid` is visual only. On `invalid` or `blur`/`submit`, synchronize `aria-invalid="true"` and `aria-describedby="<error-id>"` (with a live error message container) so screen readers announce the exact error, and clear `aria-invalid` once `input.validity.valid` becomes `true`.

---

## 2. `autocomplete` Token Matrix

Explicit `autocomplete` tokens enable password managers, autofill, and WCAG 1.3.5 (Identify Input Purpose):

| Field Purpose | `autocomplete` Value | Recommended `inputmode` / `type` |
|---|---|---|
| Username / login | `username` (or `username webauthn` for passkey conditional UI) | `type="text"` or `type="email"` |
| Current password | `current-password` | `type="password"` |
| New password | `new-password` | `type="password"` |
| SMS / email OTP | `one-time-code` | `inputmode="numeric"` |
| Full name / given / family | `name`, `given-name`, `family-name` | `type="text"` |
| Street / postal / country | `street-address`, `postal-code`, `country` | `type="text"` |
| Card number / exp / CVC | `cc-number`, `cc-exp`, `cc-csc` | `inputmode="numeric"` |

Never set `autocomplete="off"` on login or checkout fields to fight password managers; browsers intentionally ignore it for credentials.

---

## 3. Customizable `<select>` (`appearance: base-select`)

Modern Chromium-based browsers support styling the native `<select>` button and its top-layer dropdown (`::picker(select)`) while preserving native keyboard navigation, accessibility, and form submission (experimental/limited support — degrades gracefully to native `<select>`):

```css
select.custom-select,
select.custom-select::picker(select) {
  appearance: base-select;
}

select.custom-select::picker(select) {
  border: 1px solid var(--border-subtle);
  border-radius: 0.5rem;
  padding: 0.25rem;
}

select.custom-select option:checked {
  font-weight: 600;
}
```

Use `<selectedcontent></selectedcontent>` inside a `<button>` child of `<select>` to mirror rich option markup (icons, badges) into the closed button. Keep text content meaningful so browsers without `base-select` still render a clean native dropdown.

---

## 4. `field-sizing: content` and Native `<input type="checkbox" switch>`

- **Auto-growing textareas & inputs without JS ResizeObserver:**
  ```css
  textarea.auto-grow {
    field-sizing: content;
    min-block-size: 3lh;
    max-block-size: 16lh;
  }
  ```
  Always set `min-block-size` and `max-block-size` (or `min-inline-size` / `max-inline-size` on `<input>`) so empty controls do not collapse to zero width and huge pastes do not blow out the viewport. Note: `field-sizing` has limited cross-engine support; standard `rows="3"` provides a clean fallback.
- **Native switch control:** `<input type="checkbox" switch>` renders a native toggle switch in supporting browsers (Safari/WebKit) and falls back cleanly to a checkbox elsewhere. Pair with `<label>` as with any checkbox.

---

## 5. WebOTP and IME-Safe Enter Handling

### WebOTP (`OTPCredential`)

Always pair `autocomplete="one-time-code"` with an `AbortController` so the pending request cancels when the form unmounts or submits manually (Chromium mobile progressive enhancement):

```js
if ('OTPCredential' in window) {
  const ac = new AbortController();
  form.addEventListener('submit', () => ac.abort(), { once: true });
  navigator.credentials.get({ otp: { transport: ['sms'] }, signal: ac.signal })
    .then((otp) => { if (otp?.code) otpInput.value = otp.code; })
    .catch(() => {}); // ignore abort or timeout
}
```

### IME-Safe `Enter` Handling (CJK & Accented Input)

```js
// ❌ BROKEN — submits chat/search when user presses Enter to confirm Japanese/Chinese IME composition
input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') submitMessage();
});

// ✅ CORRECT — ignore Enter during active IME composition
input.addEventListener('keydown', (e) => {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    submitMessage();
  }
});
```

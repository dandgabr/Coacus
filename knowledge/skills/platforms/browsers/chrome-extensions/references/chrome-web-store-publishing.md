<!-- Adapted from GoogleChrome/modern-web-guidance-src (Apache-2.0), Copyright Google LLC; modified for Coacus -->

# Chrome Web Store Publishing (`CHROMEWEBSTORE.md`, Privacy, Review Checklist)

> **Sources (`resolved 2026-12-15`):** Chrome Web Store Program Policies (`https://developer.chrome.com/docs/webstore/program-policies/`), Listing Best Practices (`https://developer.chrome.com/docs/webstore/best_listing/`), Prepare for Review (`https://developer.chrome.com/docs/webstore/review-process/`).

## 1. `CHROMEWEBSTORE.md` Single Source of Truth

Create `CHROMEWEBSTORE.md` in the extension project root whenever preparing an extension for publication, and update it on every user-facing feature change, manifest permission change, release, or rejection response.

### Required Sections
- **Store Listing**: Extension Name (exact match to `manifest.json`, ≤ 75 chars), Short Description (≤ 132 chars, verb-first), Detailed Description (plain text with line breaks — CWS strips Markdown; ≤ 16,000 chars), Category, Single Purpose (one narrow sentence), Primary Language.
- **Graphics & Assets**: Store Icon (128×128 PNG, required), 1–5 Screenshots (1280×800 or 640×400, at least 1 required), Small Promo Tile (440×280, recommended), Marquee Promo Tile (1400×560, optional).
- **Permissions Justification**: one specific, plain-English row per `permissions` and `host_permissions` entry explaining *which user-facing feature* needs it.
- **Privacy & Data Use**: explicit Yes/No table covering PII, health, financial, auth, communications, location, web history, user activity, and website content + three certification checkboxes (not sold, not used outside core purpose, not used for creditworthiness/lending) + live **Privacy Policy URL**.
- **Developer Info, Version History, and Review/Rejection Notes**.

## 2. Store Copy & Implementation-Detail Rule

Lead with function, not hype or internals. Strip all API, framework, and architecture names (`MutationObserver`, `Shadow DOM`, `Service Worker`, `chrome.storage.sync`, `declarativeNetRequest`, React, TypeScript):

| ❌ Implementation detail (cut) | ✅ User benefit (keep) |
|---|---|
| "Uses a MutationObserver to detect page changes" | "Automatically detects new content as you browse" |
| "Built with custom elements and Shadow DOM" | "Works seamlessly without affecting page styles" |
| "Your settings sync via chrome.storage.sync" | "Your settings sync across all your devices" |
| "Implements declarativeNetRequest for filtering" | "Blocks ads and trackers without reading your page content" |

## 3. Privacy Policy Requirements

A live, publicly accessible Privacy Policy URL (GitHub Pages, project site, Notion — never behind login or 404) is **required** if the extension handles personal/sensitive data, transmits any data off-device (including `chrome.storage.sync` or `fetch()` analytics/error reporting), or requests sensitive permissions (`identity`, `cookies`, `webRequest`, `browsingData`, `history`, `bookmarks`, `topSites`, `<all_urls>`).

Cover: (1) exact data collected, (2) storage/transmission location, (3) feature purpose, (4) named third-party services, (5) data sharing statement, (6) retention & user deletion controls, (7) policy change notice, (8) contact email. The policy text MUST match the CWS Data Use disclosure checkboxes verbatim.

## 4. Pre-Publish Review Checklist & Common Rejections

- [ ] `manifest_version` is `3`; version strictly greater than currently published version; `name` matches listing; `description` ≤ 132 chars.
- [ ] Minimum permissions only: prefer `activeTab` over `tabs` + `<all_urls>`; remove unused permissions; justify every remaining entry.
- [ ] Narrow Single Purpose statement (one clear function, no bundled unrelated tools).
- [ ] No remote hosted code execution; no obfuscated code (standard minification is permitted, exclude `.map` source maps from the ZIP).
- [ ] No trademark violations in name, icons, or screenshots; screenshots match current UI.
- [ ] Tested unpacked on target sites and restricted pages (`chrome://`) without console errors.
- [ ] ZIP excludes `.git/`, `node_modules/`, `.env`, `*.map`, tests, build configs, `CHROMEWEBSTORE.md`, `README.md`, and store asset folders.

### Top Rejection Recovery
1. **Excessive permissions** → narrow `host_permissions` to specific domains, swap to `activeTab` where valid, strengthen justifications.
2. **Disclosure mismatch** → audit every `fetch()`, `chrome.storage.sync`, and telemetry call; align form + privacy policy.
3. **Code readability / remote code** → bundle all JS locally, disable obfuscation, ship clean minified output.
4. **Deferred publishing** → optionally hold manual release after approval (must publish within 30 days).

## 5. Portable Python Packaging Helper

```python
import json
import zipfile
from pathlib import Path

EXCLUDE_DIRS = {".git", "node_modules", "tests", "__tests__", "store-assets"}
EXCLUDE_FILES = {"CHROMEWEBSTORE.md", "README.md", "CHANGELOG.md", ".env", ".DS_Store"}
EXCLUDE_SUFFIXES = {".map", ".zip", ".py"}

root = Path(".")
manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
out = root / f"extension-v{manifest['version']}.zip"

with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if rel.name in EXCLUDE_FILES or rel.suffix in EXCLUDE_SUFFIXES:
            continue
        zf.write(path, rel.as_posix())
print(f"Packaged {out} ({out.stat().st_size} bytes)")
```

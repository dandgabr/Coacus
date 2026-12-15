---
name: search-duckduckgo
description: >-
  Guides DuckDuckGo web search query engineering using !bangs, exact phrases,
  exclusions, structural operators (site:, filetype:, intitle:, inurl:),
  regional (kl=) and date (df=) URL parameters, and Lite/HTML endpoints while
  avoiding automation rate-limit pitfalls.
---

# DuckDuckGo Search Engineering

Engine-specific query syntax, URL filtering parameters, and operational guardrails for **DuckDuckGo** web search.

## Sibling Disambiguation

- **Self-hosted metasearch with structured JSON API**: use [search-searxng](../search-searxng/SKILL.md).
- **Authenticated commercial API with independent index, News, Discussions, and Goggles**: use [search-brave](../search-brave/SKILL.md).
- **Non-SEO indie indices (Marginalia, Mojeek) and direct primary-source APIs**: use [search-open-indices](../search-open-indices/SKILL.md).
- **Cross-engine research methodology, RRF fusion, and evidence floor**: use [web-search-specialist](../../../roles/web-search-specialist/SKILL.md).

---

## 1. Search Operators & Modifiers

DuckDuckGo aggregates upstream indices without user-profile personalization (*anti-tracking*, no filter bubble). Combine operators concisely rather than writing long natural-language sentences.

| Operator | Syntax | Behavior | Example |
| :--- | :--- | :--- | :--- |
| **Exact phrase** | `"exact phrase"` | Forces literal word sequence (exactness may soften on sparse upstream matches). | `"RFC 9309" "longest match"` |
| **Exclusion** | `-term` | Excludes pages containing the word or operator target (no space after `-`). | `postgres vacuum -heroku -aws` |
| **Domain scope** | `site:domain.tld` | Restricts results to a domain, subdomain, or TLD; prefix with `-` to exclude. | `site:docs.python.org asyncio -site:bugs.python.org` |
| **File type** | `filetype:ext` or `f:ext` | Filters by document format (`pdf`, `doc`, `docx`, `xls`, `xlsx`, `ppt`, `pptx`, `html`). | `"annual security report" filetype:pdf` |
| **Title match** | `intitle:term` or `t:term` | Requires term in the HTML `<title>`. | `intitle:"release notes" site:sqlite.org` |
| **URL path match** | `inurl:term` | Requires term in the page URL. | `inurl:changelog "breaking change" site:github.com` |
| **Bangs** | `!shortcut query` | Redirects immediately to an external site's native search (interactive/browser workflows). | `!w TLS 1.3`, `!gh "pyproject.toml"`, `!rfc 9110`, `!arxiv diffusion` |

---

## 2. URL Parameters & Lightweight Endpoints

When constructing direct search URLs or using lightweight HTTP endpoints, control locale and recency via query parameters:

| Parameter | Values | Purpose |
| :--- | :--- | :--- |
| **`q`** | URL-encoded string | Search query including operators. |
| **`kl`** | Region-language code (`us-en`, `uk-en`, `br-pt`, `de-de`, `wt-wt`) | Pins regional bias (`wt-wt` requests no region bias). |
| **`df`** | `d` (past day), `w` (past week), `m` (past month), `y` (past year) | Restricts results to a rolling recency window. |
| **`kp`** | `1` (strict), `-1` (moderate), `-2` (off) | Safe-search level. |

### Lightweight Endpoints (No JavaScript Required)

- **HTML endpoint:** `https://html.duckduckgo.com/html/?q=<query>&kl=us-en&df=m`
- **Lite endpoint:** `https://lite.duckduckgo.com/lite/?q=<query>&kl=us-en&df=m`

Both endpoints return minimal HTML without client-side scripts, keeping token overhead low for text extraction.

---

## 3. Query Pitfalls (`❌ BROKEN` vs `✅ CORRECT`)

- **Bang inside programmatic API/HTML scraping:**
  - ❌ BROKEN: `GET https://html.duckduckgo.com/html/?q=!w+http3` (returns an HTTP redirect to Wikipedia instead of structured DuckDuckGo search results).
  - ✅ CORRECT: `GET https://html.duckduckgo.com/html/?q=site:en.wikipedia.org+%22HTTP%2F3%22` (keeps results inside DuckDuckGo when automated parsing is expected; reserve `!bangs` for direct navigation).
- **Space after minus sign:**
  - ❌ BROKEN: `kubernetes ingress - nginx` (treats `-` as punctuation and still searches for `nginx`).
  - ✅ CORRECT: `kubernetes ingress -nginx`
- **Assuming Instant Answer API returns full web results:**
  - ❌ BROKEN: Querying `https://api.duckduckgo.com/?q=latest+cve&format=json` expecting web SERP links (the Instant Answer API only returns encyclopedic/ZeroClickInfo abstracts and frequently returns empty payloads for long-tail queries).
  - ✅ CORRECT: Use `html.duckduckgo.com/html/` or `lite.duckduckgo.com/lite/` for occasional low-volume lookups, or route high-volume programmatic searches to [search-searxng](../search-searxng/SKILL.md) or [search-brave](../search-brave/SKILL.md).
- **Over-stacking incompatible operators:**
  - ❌ BROKEN: `intitle:a inurl:b filetype:pdf site:c.org "d" "e" -f -g` (upstream index often returns zero results when too many strict constraints are combined).
  - ✅ CORRECT: Start with `site:` + `filetype:` + 1–2 discriminating quoted terms, then add `-exclusions` iteratively.

---

## 4. Pagination, Rate Limits & Automation Caveats

- **No official public Web SERP JSON API:** DuckDuckGo does not offer an official high-volume web-search JSON API. The Instant Answer endpoint (`api.duckduckgo.com`) is strictly for quick entity summaries.
- **Anti-bot & rate limiting:** Repeated or parallel requests to `html.duckduckgo.com` or `lite.duckduckgo.com` trigger `HTTP 202` / `HTTP 403` / CAPTCHA interstitials. Never attempt to bypass or solve CAPTCHAs; immediately fall back to [search-searxng](../search-searxng/SKILL.md) or [search-brave](../search-brave/SKILL.md).
- **Pagination:** The HTML endpoint paginates via form-encoded `POST` continuation tokens (`s`, `dc`, `vqd`) embedded in the "Next" form of the previous page rather than a simple `page=2` parameter. For reliable multi-page retrieval, prefer an engine with native JSON pagination.
- **Anti-tracking benefit:** Because DuckDuckGo does not personalize results per user profile, it is well suited for neutral baseline checks and verifying whether a page ranks organically outside personalized search bubbles.

---

## Version Sources

- DuckDuckGo Search Syntax Help: `https://duckduckgo.com/duckduckgo-help-pages/results/syntax/` (resolved 2026-12-15)
- DuckDuckGo URL Parameters Reference: `https://duckduckgo.com/duckduckgo-help-pages/settings/params/` (resolved 2026-12-15)
- DuckDuckGo Bangs Directory: `https://duckduckgo.com/bangs` (resolved 2026-12-15)

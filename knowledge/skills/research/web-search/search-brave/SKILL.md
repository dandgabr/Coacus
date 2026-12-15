---
name: search-brave
description: >-
  Guides Brave Search API queries across Web, News, and Discussions endpoints
  using search operators, freshness windows (pd/pw/pm/py or custom dates),
  country and search_lang filters, Goggles re-ranking (goggles_id), and
  X-Subscription-Token authentication.
---

# Brave Search API Engineering

Programmatic web, news, and community discussion search using the **Brave Search API**, backed by Brave's independent web index.

## Sibling Disambiguation

- **Zero-key privacy lookup via Lite/HTML endpoints**: use [search-duckduckgo](../search-duckduckgo/SKILL.md).
- **Self-hosted metasearch aggregating multiple engines**: use [search-searxng](../search-searxng/SKILL.md).
- **Non-SEO indie indices (Marginalia, Mojeek) and direct primary-source APIs**: use [search-open-indices](../search-open-indices/SKILL.md).
- **Cross-engine research methodology, RRF fusion, and evidence floor**: use [web-search-specialist](../../../roles/web-search-specialist/SKILL.md).

---

## 1. Core Endpoints & Authentication

Authenticate every request with the `X-Subscription-Token` header populated from `{env:BRAVE_API_KEY}` and request gzip compression (`Accept-Encoding: gzip`).

| Endpoint | URL | Best For |
| :--- | :--- | :--- |
| **Web Search** | `GET https://api.search.brave.com/res/v1/web/search` | General web pages, docs, PDFs, discussions, and rich verticals. |
| **News Search** | `GET https://api.search.brave.com/res/v1/news/search` | Timely reporting, advisories, and breaking announcements. |
| **Discussions (via Web)** | `GET https://api.search.brave.com/res/v1/web/search?result_filter=discussions` | Forum threads, developer Q&A, and community issue reports. |

```http
GET https://api.search.brave.com/res/v1/web/search?q=site:ietf.org+"RFC+9309"&freshness=py&country=ALL&search_lang=en&count=10
Accept: application/json
Accept-Encoding: gzip
X-Subscription-Token: {env:BRAVE_API_KEY}
```

---

## 2. Query Parameters & Search Operators

### A. API Filter Parameters

| Parameter | Values / Format | Description |
| :--- | :--- | :--- |
| **`q`** | String (max ~400 chars / 50 words) | Search query; supports inline operators when `operators=true` (default). |
| **`freshness`** | `pd` (24h), `pw` (7d), `pm` (31d), `py` (365d), or `YYYY-MM-DDtoYYYY-MM-DD` | Filters pages by discovery/publication recency. |
| **`country`** | 2-letter ISO 3166-1 alpha-2 (`US`, `BR`, `DE`, `GB`) or `ALL` | Geographic market bias (`ALL` disables country localization). |
| **`search_lang`** | ISO language code (`en`, `pt-br`, `es`, `de`) | Filters result content language. |
| **`result_filter`** | Comma-separated (`web`, `news`, `discussions`, `faq`, `infobox`, `videos`) | Restricts returned JSON sections to save tokens and latency. |
| **`goggles_id`** / **`goggles`** | Hosted Goggle URL or ID | Applies custom re-ranking/boost/discard rules on top of Brave's index. |
| **`count`** | Integer `1`–`20` (Web default `20`) | Results per page. |
| **`offset`** | Integer `0`–`9` | 0-based page offset for pagination. |
| **`safesearch`** | `off`, `moderate`, `strict` | Adult content filter. |
| **`extra_snippets`** | `true` / `false` | Returns up to 5 additional excerpt snippets per result (plan-dependent). |

### B. Inline Search Operators

| Operator | Syntax | Example |
| :--- | :--- | :--- |
| **Domain scope** | `site:domain.tld` | `site:nvd.nist.gov "CVE-2025"` |
| **File type** | `filetype:ext` | `"architecture specification" filetype:pdf` |
| **Title match** | `intitle:term` | `intitle:"migration guide" site:docs.python.org` |
| **URL match** | `inurl:term` | `inurl:security-advisory site:github.com` |
| **Exact phrase** | `"phrase"` | `"Zero Trust Architecture"` |
| **Exclusion** | `-term` | `rust async runtime -tokio` |

---

## 3. Query Pitfalls (`❌ BROKEN` vs `✅ CORRECT`)

- **Passing API key in the URL query string:**
  - ❌ BROKEN: `GET https://api.search.brave.com/res/v1/web/search?q=test&api_key=...` (rejected with `401 Unauthorized` and risks leaking credentials into logs).
  - ✅ CORRECT: Send `X-Subscription-Token: {env:BRAVE_API_KEY}` strictly in the HTTP request header.
- **Wrong custom `freshness` range separator:**
  - ❌ BROKEN: `freshness=2026-01-01..2026-06-01` or `freshness=2026-01-01:2026-06-01`
  - ✅ CORRECT: `freshness=2026-01-01to2026-06-01` (lowercase `to` between ISO dates).
- **Requesting full vertical payloads when only web links are needed:**
  - ❌ BROKEN: Omitting `result_filter` and `count`, pulling 20 web results plus videos, news, and infoboxes into context.
  - ✅ CORRECT: Set `result_filter=web&count=5` (or `result_filter=discussions&count=5`) to minimize token consumption.
- **Treating `offset` as a result index instead of a page index:**
  - ❌ BROKEN: Passing `offset=20` expecting results 21–40 (Brave caps `offset` at `9`, representing page index, not item index).
  - ✅ CORRECT: Use `offset=0` for page 1, `offset=1` for page 2, up to `offset=9`.

---

## 4. Pagination, Rate Limits & Goggles Strategy

- **Pagination:** Page via `offset=0..9` with `count=1..20`. Check `query.more_results_available` before requesting the next offset.
- **Rate limits & plan gating:** Free and paid tiers enforce per-second (typically 1 req/s on Free, higher on Base/Pro) and monthly request quotas. Monitor `X-RateLimit-Remaining` and `X-RateLimit-Reset` response headers, and handle `HTTP 429` with exponential backoff. Plan-restricted features (such as `news/search` or `extra_snippets` on lower tiers) return structured errors like `OPTION_NOT_IN_PLAN`.
- **Custom re-ranking with Goggles:** Pass `goggles_id=<url>` to boost primary technical documentation domains (e.g., official specs, `.edu`, `.gov`, GitHub) and demote SEO content farms without hand-writing long `-site:` exclusion lists.

---

## Version Sources

- Brave Search API Web Search Reference: `https://api-dashboard.search.brave.com/app/documentation/web-search/get-started` (resolved 2026-12-15)
- Brave Search API Query Parameters & Freshness: `https://api-dashboard.search.brave.com/app/documentation/web-search/query` (resolved 2026-12-15)
- Brave Search API News Search Reference: `https://api-dashboard.search.brave.com/app/documentation/news-search/query` (resolved 2026-12-15)
- Brave Goggles Specification: `https://github.com/brave/goggles-quickstart` (resolved 2026-12-15)

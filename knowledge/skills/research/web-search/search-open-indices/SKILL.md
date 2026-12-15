---
name: search-open-indices
description: >-
  Guides open, non-SEO web discovery using Marginalia Search (API and special:
  tags), Mojeek (independent crawler operators and API), and direct
  primary-source lookups against Wikipedia/Wikidata REST APIs, MDN, W3C/WHATWG,
  and the IETF RFC Editor.
---

# Open Indices & Direct Primary-Source Lookup

High-signal discovery across independent, non-SEO web indices (**Marginalia Search**, **Mojeek**) and direct authoritative primary-source endpoints (**Wikipedia/Wikidata**, **MDN**, **W3C/WHATWG**, **RFC Editor**) to bypass commercial content farms.

## Sibling Disambiguation

- **General privacy web search with Lite/HTML endpoints**: use [search-duckduckgo](../search-duckduckgo/SKILL.md).
- **Self-hosted metasearch aggregating mainstream engines**: use [search-searxng](../search-searxng/SKILL.md).
- **Commercial independent index with News, Discussions, and Goggles**: use [search-brave](../search-brave/SKILL.md).
- **Peer-reviewed and preprint scientific literature**: use [search-openalex](../../scientific-search/search-openalex/SKILL.md) or [search-arxiv](../../scientific-search/search-arxiv/SKILL.md).
- **Cross-engine research methodology, RRF fusion, and evidence floor**: use [web-search-specialist](../../../roles/web-search-specialist/SKILL.md).

---

## 1. Marginalia Search (Non-Commercial / Technical Web)

Marginalia Search prioritizes lightweight, text-heavy, non-commercial websites—ideal for deep engineering blogs, personal research notes, and protocol explainers buried by SEO spam.

### API Endpoint & Parameters
- **Endpoint:** `GET https://api2.marginalia-search.com/search`
- **Authentication:** HTTP header `API-Key: {env:MARGINALIA_API_KEY}` (use `public` only for light ad-hoc testing under shared limits).

| Parameter | Values | Description |
| :--- | :--- | :--- |
| **`query`** | String (required) | Search terms and modifiers. |
| **`count`** | Integer `1`–`100` | Maximum results to return. |
| **`page`** | Integer >= `1` | 1-based page number. |
| **`dc`** | Integer `1`–`100` | Maximum results allowed per domain (domain cap). |
| **`timeout`** | Integer `50`–`250` | Server-side query timeout in milliseconds. |
| **`nsfw`** | `0` (default), `1` (stricter filter) | Content filtering level. |

### Structural Modifiers
- **`site:domain.tld`**: Restrict to a domain.
- **Technical/content tags** (negate with `-` to strip bloat): `special:scripts`, `special:tracking`, `special:affiliate`, `special:cookies`, `special:media`. Example: `b-tree implementation -special:tracking -special:affiliate`.

---

## 2. Mojeek (Independent Crawler & Zero-Tracking API)

Mojeek maintains its own independent web crawler and index (not syndicated from Google or Bing), making it valuable for independent triangulation.

### API Endpoint & Parameters
- **Endpoint:** `GET https://api.mojeek.com/search?q=<query>&api_key={env:MOJEEK_API_KEY}&fmt=json`
- **Key parameters:** `q` (query), `fmt=json` (JSON response), `t` (results per page), `s` (1-based start offset), `lb` (language boost, e.g., `EN`), `rb` (region boost).

### Native Search Operators

| Operator | Syntax | Function |
| :--- | :--- | :--- |
| **Site / TLD** | `site:domain.tld` or `site:gov` | Domain or TLD scope. |
| **Field targeting** | `intitle:`, `intext:`, `inurl:`, `inanchor:` | Match single term in title, body, URL, or inbound anchor text. |
| **All-terms targeting** | `allintitle:`, `allintext:`, `allinurl:`, `allinanchor:` | Applies operator to all trailing query terms. |
| **Temporal bounds** | `since:YYYYMMDD`, `before:YYYYMMDD` (or `day`/`month`/`year`) | Filters by last-modified or index date. |

---

## 3. Direct Primary-Source Lookup Patterns

When the authoritative publisher is already known, skip general search engines and query the primary registry directly:

| Source | Direct Lookup Pattern | Use Case |
| :--- | :--- | :--- |
| **Wikipedia REST API** | `GET https://en.wikipedia.org/api/rest_v1/page/summary/<Title>` | Concise entity grounding and canonical URLs (low token cost). |
| **Wikidata REST / SPARQL** | `GET https://www.wikidata.org/w/api.php?action=wbsearchentities&search=<term>&language=en&format=json` | Disambiguating Q-IDs, standards, organizations, and identifiers. |
| **IETF RFC Editor** | `GET https://www.rfc-editor.org/rfc/rfc<num>.txt` or `https://datatracker.ietf.org/doc/rfc<num>/` | Normative internet protocol specifications and obsoleted-by status. |
| **MDN Web Docs** | `GET https://developer.mozilla.org/api/v1/search?q=<term>&locale=en-US` | Web platform APIs, HTTP headers, CSS/JS specs, and browser compatibility. |
| **W3C / WHATWG** | `site:w3.org/TR/` or `https://spec.whatwg.org/` | Living standards and W3C Recommendation status. |

---

## 4. Query Pitfalls (`❌ BROKEN` vs `✅ CORRECT`)

- **Using Marginalia for breaking news or commercial product pricing:**
  - ❌ BROKEN: Querying Marginalia for "today's cloud pricing" or "breaking security advisory" (Marginalia intentionally downranks commercial sites and does not optimize for real-time news).
  - ✅ CORRECT: Use Marginalia for deep technical essays, specs, and indie docs; route breaking news to [search-brave](../search-brave/SKILL.md).
- **Using Google's `after:`/`before:` syntax on Mojeek:**
  - ❌ BROKEN: `after:2025-01-01` on Mojeek (Mojeek uses `since:` with compact `YYYYMMDD`, not `after:YYYY-MM-DD`).
  - ✅ CORRECT: `since:20250101 before:20260101` on Mojeek.
- **Scraping full Wikipedia HTML instead of the REST summary endpoint:**
  - ❌ BROKEN: Fetching full `en.wikipedia.org/wiki/...` HTML (tens of thousands of tokens of navigation chrome and infobox markup).
  - ✅ CORRECT: Query `/api/rest_v1/page/summary/<Title>` first; fetch specific sections only if needed.
- **Assuming an RFC is current without checking status:**
  - ❌ BROKEN: Citing `rfc2616.txt` for HTTP/1.1 without checking Datatracker status (obsoleted by RFC 7230–7235 and RFC 9110/9112).
  - ✅ CORRECT: Check `datatracker.ietf.org/doc/rfc<num>/` for `Obsoleted by` / `Updated by` links.

---

## 5. Pagination & Rate Limits

- **Marginalia:** Respect strict rate limits on the shared `public` key (space requests >= 1–2s apart); request a dedicated key for automated workloads. Paginate with `page=1, 2, ...` and set `dc=1` or `dc=2` to prevent one domain from dominating results.
- **Mojeek:** Commercial API plans meter per-request quotas; paginate with `s` (start index) and `t` (count) and pass `fmt=json`.
- **Wikimedia & IETF:** Always send a descriptive `User-Agent` header with contact information per Wikimedia Robot Policy; respect `429 Retry-After` headers.

---

## Version Sources

- Marginalia Search API Documentation: `https://about.marginalia-search.com/article/api/` (resolved 2026-12-15)
- Mojeek Search Operators & API Documentation: `https://www.mojeek.com/support/operators.html` and `https://www.mojeek.com/services/api.html` (resolved 2026-12-15)
- Wikimedia REST API Documentation: `https://en.wikipedia.org/api/rest_v1/` (resolved 2026-12-15)
- MDN Search API & IETF Datatracker: `https://developer.mozilla.org/` and `https://datatracker.ietf.org/` (resolved 2026-12-15)

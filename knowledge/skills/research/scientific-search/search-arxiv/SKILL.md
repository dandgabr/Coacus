---
name: search-arxiv
description: >-
  Guides arXiv preprint discovery via the Atom API (export.arxiv.org/api/query)
  using field prefixes (ti:, au:, abs:, co:, jr:, cat:, all:), boolean logic
  (AND, OR, ANDNOT), submittedDate range filtering, sortBy/sortOrder,
  pagination, and the 1-request-per-3-seconds polite rate limit.
---

# arXiv Atom API Search

Query engineering, category filtering, date-range syntax, and rate-limit discipline for the **arXiv API** (`export.arxiv.org/api/query`), covering physics, mathematics, computer science, quantitative biology, quantitative finance, statistics, and economics preprints.

## Sibling Disambiguation

- **Multidisciplinary open scholarly graph with rich filters and citation counts**: use [search-openalex](../search-openalex/SKILL.md).
- **Citation-graph traversal (forward/backward snowballing) and TLDR summaries**: use [search-semantic-scholar](../search-semantic-scholar/SKILL.md).
- **Biomedical / clinical literature with MeSH and PMC full-text XML**: use [search-pubmed-epmc](../search-pubmed-epmc/SKILL.md).
- **DOI resolution, Crossref member metadata, DOAJ, and SciELO/BDTD**: use [search-crossref-scielo](../search-crossref-scielo/SKILL.md).
- **Systematic review methodology (PRISMA, PRESS) and retrieval provenance**: use [academic-scientific-research](../../../domains/academic/academic-scientific-research/SKILL.md) and [scientific-data-retrieval](../../../domains/academic/scientific-data-retrieval/SKILL.md).

---

## 1. Endpoint & Core Query Parameters

- **Endpoint:** `GET https://export.arxiv.org/api/query` (returns Atom 1.0 XML; no API key required).

```http
GET https://export.arxiv.org/api/query?search_query=cat:cs.AI+AND+ti:%22speculative+decoding%22+AND+submittedDate:[202501010000+TO+202612312359]&sortBy=submittedDate&sortOrder=descending&start=0&max_results=10
```

| Parameter | Values / Format | Description |
| :--- | :--- | :--- |
| **`search_query`** | Prefixed Lucene-like expression | Boolean query across metadata fields. |
| **`id_list`** | Comma-separated arXiv IDs (e.g., `2401.00001,1706.03762`) | Direct lookup of known papers (preferred over `id:` in `search_query`). |
| **`start`** | 0-based integer (default `0`) | Pagination offset. |
| **`max_results`** | Integer (default `10`, recommended <= `100` per slice, hard cap `2000` per call, `30000` total) | Number of entries returned in the slice. |
| **`sortBy`** | `relevance` (default), `lastUpdatedDate`, `submittedDate` | Primary sort attribute. |
| **`sortOrder`** | `ascending`, `descending` | Sort direction. |

---

## 2. Field Prefixes, Booleans & Date Ranges

| Prefix | Target Field | Example |
| :--- | :--- | :--- |
| **`ti:`** | Title | `ti:"retrieval augmented generation"` |
| **`au:`** | Author | `au:Vaswani` or `au:"Bengio, Yoshua"` |
| **`abs:`** | Abstract | `abs:"formal verification"` |
| **`co:`** | Author comment (venue acceptance, page count) | `co:"accepted at NeurIPS"` |
| **`jr:`** | Journal reference | `jr:"Nature"` |
| **`cat:`** | Subject category (e.g., `cs.CL`, `cs.CR`, `stat.ML`, `quant-ph`) | `cat:cs.CR` |
| **`rn:`** | Report number | `rn:MIT-CSAIL-TR` |
| **`all:`** | All indexed fields | `all:"zero knowledge"` |
| **`submittedDate:`** | Submission timestamp (`YYYYMMDDHHMM`, GMT) | `submittedDate:[202501010000 TO 202512312359]` |

### Boolean & Grouping Rules
- **Operators (must be uppercase):** `AND`, `OR`, `ANDNOT` (not `NOT`).
- **Grouping:** Use URL-encoded parentheses `%28...%29` around `OR` clauses when combining with `AND`: `(cat:cs.AI OR cat:cs.LG) AND ti:"mixture of experts"`.
- **Exact phrases:** Wrap multi-word terms in URL-encoded double quotes `%22...%22` with `+` between words.

---

## 3. Query Pitfalls (`❌ BROKEN` vs `✅ CORRECT`)

- **Using `NOT` instead of `ANDNOT`:**
  - ❌ BROKEN: `cat:cs.SE NOT ti:survey` (`NOT` is not a valid arXiv API boolean operator and yields malformed/unexpected matches).
  - ✅ CORRECT: `cat:cs.SE ANDNOT ti:survey`
- **Malformed `submittedDate` format (missing hours/minutes or using ISO hyphens):**
  - ❌ BROKEN: `submittedDate:[2025-01-01 TO 2025-12-31]`
  - ✅ CORRECT: `submittedDate:[202501010000 TO 202512312359]` (12-digit `YYYYMMDDHHMM` UTC/GMT timestamps, uppercase `TO`).
- **Looking up known IDs via `search_query=id:...` instead of `id_list`:**
  - ❌ BROKEN: `search_query=id:1706.03762` (slower and less reliable than direct ID resolution).
  - ✅ CORRECT: `id_list=1706.03762` (or `1706.03762v7` for a pinned version).
- **Treating arXiv preprints as peer-reviewed publications:**
  - ❌ BROKEN: Citing an arXiv preprint as a peer-reviewed journal paper without checking `<arxiv:journal_ref>` or `<arxiv:doi>`.
  - ✅ CORRECT: Flag arXiv results as preprints unless a verified DOI / journal reference confirms peer-reviewed publication (cross-check via [search-crossref-scielo](../search-crossref-scielo/SKILL.md) or [search-openalex](../search-openalex/SKILL.md)).

---

## 4. Pagination & Rate Limits

- **Polite pacing (mandatory):** Wait **at least 3 seconds** between sequential API requests and limit to a **single connection** per client. Parallel bursts trigger `HTTP 429` or `HTTP 503` bans.
- **Slice sizing:** Keep `max_results` small (10–50 for agent screening; <= 2000 max per call). Total retrievable depth per query is capped at `30,000` (`start + max_results <= 30000`); split broader harvests by `submittedDate` windows.
- **Empty-feed retries:** Occasionally arXiv returns a valid Atom feed with `0` entries under transient load even when `opensearch:totalResults > 0`; retry once after a 3–5 second backoff before concluding a slice is empty.

---

## Version Sources

- arXiv API User's Manual: `https://info.arxiv.org/help/api/user-manual.html` (resolved 2026-12-15)
- arXiv API Basics & Terms of Use: `https://info.arxiv.org/help/api/basics.html` (resolved 2026-12-15)
- arXiv Category Taxonomy: `https://arxiv.org/category_taxonomy` (resolved 2026-12-15)

---
name: search-pubmed-epmc
description: >-
  Guides biomedical and life-sciences literature retrieval via NCBI E-utilities
  (esearch, esummary, efetch) and Europe PMC REST API, covering MeSH ([mh]),
  [tiab], [au], [dp], OPEN_ACCESS:y, SRC:MED/PPR, boolean grouping, cursorMark
  pagination, and NCBI API key rate limits.
---

# PubMed (NCBI E-utilities) & Europe PMC Search

Structured biomedical, clinical, and life-sciences literature search across **NCBI PubMed / PMC (E-utilities)** and the **Europe PMC REST API** (including MEDLINE, PMC full-text XML, and bioRxiv/medRxiv preprints).

## Sibling Disambiguation

- **Multidisciplinary open scholarly graph outside biomedicine**: use [search-openalex](../search-openalex/SKILL.md).
- **CS/physics/math preprints**: use [search-arxiv](../search-arxiv/SKILL.md).
- **Citation-graph snowballing and TLDRs**: use [search-semantic-scholar](../search-semantic-scholar/SKILL.md).
- **Crossref DOI metadata, DOAJ, and Latin American SciELO/BDTD**: use [search-crossref-scielo](../search-crossref-scielo/SKILL.md).
- **PRISMA/PRESS systematic review protocol**: use [academic-scientific-research](../../../domains/academic/academic-scientific-research/SKILL.md) and [scientific-data-retrieval](../../../domains/academic/scientific-data-retrieval/SKILL.md).

---

## 1. NCBI E-utilities Pipeline (`esearch` -> `esummary` / `efetch`)

- **Base URL:** `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/`
- **Authentication:** Optional `api_key={env:NCBI_API_KEY}` (raises limit from 3 req/s to 10 req/s). Always pass `tool=<app_name>&email={env:NCBI_EMAIL}`.

| Step / Utility | Endpoint | Purpose |
| :--- | :--- | :--- |
| **1. Search IDs** | `esearch.fcgi?db=pubmed&term=<query>&retmode=json&retmax=20` | Returns matching PMIDs, total `count`, and `querytranslation`. |
| **2. Summaries** | `esummary.fcgi?db=pubmed&id=<comma_pmids>&retmode=json` | Lightweight JSON bibliographic metadata (title, authors, journal, pubdate, DOI). |
| **3. Full Records** | `efetch.fcgi?db=pubmed&id=<comma_pmids>&retmode=xml` | Complete PubMed XML including abstracts, MeSH headings, and grant IDs (`db=pmc` for OA full-text XML). |

### PubMed Field Tags

| Tag | Scope | Example |
| :--- | :--- | :--- |
| **`[mh]` / `[MeSH Terms]`** | Controlled MeSH vocabulary (exploded by default; use `[mh:noexp]` to disable) | `"Neoplasms"[mh]` |
| **`[tiab]`** | Title or Abstract free text | `"liquid biopsy"[tiab]` |
| **`[au]`** | Author (`LastName Initials`) | `Smith JA[au]` |
| **`[dp]`** | Publication date (`YYYY/MM/DD:YYYY/MM/DD[dp]`) | `2024/01/01:2026/12/31[dp]` |
| **`[pt]`** | Publication type | `"Randomized Controlled Trial"[pt]` |
| **`[la]`** | Language | `english[la]` |

---

## 2. Europe PMC REST API (Single-Step JSON & Full-Text OA)

Europe PMC returns abstracts, DOIs, citation counts, and open-access flags in a **single JSON call**, covering MEDLINE (`SRC:MED`), PMC, and preprints (`SRC:PPR` such as bioRxiv/medRxiv).

- **Endpoint:** `GET https://www.ebi.ac.uk/europepmc/webservices/rest/search`
- **No API key required.**

```http
GET https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=(%22CRISPR%22+OR+%22Cas9%22)+AND+OPEN_ACCESS:y+AND+SRC:MED+AND+PUB_YEAR:[2024+TO+2026]&resultType=core&format=json&pageSize=25&cursorMark=*
```

| Parameter / Filter | Values | Description |
| :--- | :--- | :--- |
| **`format`** | `json` (recommended), `xml` | Output format (defaults to `xml` if omitted). |
| **`resultType`** | `idlist`, `lite` (bibliographic), `core` (adds abstract, MeSH, grants, fullTextUrlList) | Controls payload verbosity and token cost. |
| **`pageSize`** | Integer `1`–`1000` (default `25`) | Results per page. |
| **`cursorMark`** | `*` initially, then `nextCursorMark` | Deep pagination cursor. |
| **`OPEN_ACCESS:y`** | Inline query filter | Restricts to Open Access articles with full-text XML available. |
| **`SRC:MED` / `SRC:PPR`** | Inline query filter | `SRC:MED` = PubMed/MEDLINE; `SRC:PPR` = preprints (bioRxiv, medRxiv, etc.). |
| **`FIRST_PDATE` / `PUB_YEAR`** | `PUB_YEAR:[2024 TO 2026]` | Publication year/date range filter. |

---

## 3. Query Pitfalls (`❌ BROKEN` vs `✅ CORRECT`)

- **Unparenthesized `OR` mixed with `AND` in PubMed / Europe PMC:**
  - ❌ BROKEN: `diabetes[tiab] OR hyperglycemia[tiab] AND metformin[tiab]` (PubMed evaluates left-to-right, producing unintended boolean grouping).
  - ✅ CORRECT: `(diabetes[tiab] OR hyperglycemia[tiab]) AND metformin[tiab]`
- **Using lowercase boolean operators (`and`, `or`, `not`):**
  - ❌ BROKEN: `cancer[mh] and immunotherapy[tiab]` (lowercase `and` is treated as a stopword or triggers Automatic Term Mapping unpredictably).
  - ✅ CORRECT: Always write `AND`, `OR`, `NOT` in uppercase and inspect PubMed's returned `querytranslation` field to verify how the engine expanded the query.
- **Forgetting `format=json` on Europe PMC:**
  - ❌ BROKEN: Calling `/europepmc/webservices/rest/search?query=sepsis` expecting JSON (Europe PMC defaults to XML).
  - ✅ CORRECT: Always pass `format=json` and `resultType=lite` (or `core` when abstracts are needed).
- **Issuing one `efetch` call per PMID in a loop:**
  - ❌ BROKEN: 200 sequential `efetch.fcgi?id=<single_pmid>` requests (hits rate limits and wastes round-trips).
  - ✅ CORRECT: Batch up to 200 PMIDs per `esummary`/`efetch` request (or use `usehistory=y` with `WebEnv` + `query_key`).

---

## 4. Pagination & Rate Limits

- **NCBI E-utilities:** Hard limit of **3 req/s** without a key, **10 req/s** with `api_key={env:NCBI_API_KEY}`; exceeding returns `HTTP 429`. For result sets > 9,999 PMIDs in `esearch`, use `usehistory=y` or split by `[dp]` date ranges.
- **Europe PMC:** No hard published req/s cap, but serialize batch harvests and keep concurrency low. Always paginate deep result sets with `cursorMark=*` -> `nextCursorMark` until `nextCursorMark` equals the previous cursor or `resultList.result` is empty.

---

## Version Sources

- NCBI E-utilities Help & Rate Limits: `https://www.ncbi.nlm.nih.gov/books/NBK25497/` (resolved 2026-12-15)
- PubMed Search Field Tags Reference: `https://pubmed.ncbi.nlm.nih.gov/help/#search-tags` (resolved 2026-12-15)
- Europe PMC RESTful Web Service Documentation: `https://europepmc.org/RestfulWebService` (resolved 2026-12-15)

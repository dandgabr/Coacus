---
name: search-crossref-scielo
description: >-
  Guides authoritative DOI metadata lookup via the Crossref Works API
  (query.*, filter=, select=, mailto=), Open Access journal/article search via
  the DOAJ v4 API, and Latin American / Portuguese-language scientific
  literature retrieval via SciELO and BDTD.
---

# Crossref, DOAJ, SciELO & BDTD Search

Authoritative DOI verification and publisher metadata via **Crossref**, peer-reviewed open-access journal discovery via **DOAJ**, and Latin American / Lusophone scientific and thesis search via **SciELO** and **BDTD**.

## Sibling Disambiguation

- **Multidisciplinary citation graph, topics, and institution faceting**: use [search-openalex](../search-openalex/SKILL.md).
- **Forward/backward citation snowballing and TLDRs**: use [search-semantic-scholar](../search-semantic-scholar/SKILL.md).
- **CS/physics/math preprints**: use [search-arxiv](../search-arxiv/SKILL.md).
- **Biomedical MeSH queries and PMC full-text XML**: use [search-pubmed-epmc](../search-pubmed-epmc/SKILL.md).
- **Systematic review methodology and citation verification**: use [academic-scientific-research](../../../domains/academic/academic-scientific-research/SKILL.md) and [scientific-data-retrieval](../../../domains/academic/scientific-data-retrieval/SKILL.md).

---

## 1. Crossref REST API (Canonical DOI & Publisher Metadata)

Crossref is the authoritative registry for scholarly DOIs deposited directly by publishers. No API key is required; pass `mailto={env:CROSSREF_MAILTO}` (or a descriptive `User-Agent` with email) to enter the faster **Polite Pool**.

- **Search works:** `GET https://api.crossref.org/works`
- **Direct DOI verification:** `GET https://api.crossref.org/works/<doi>`

```http
GET https://api.crossref.org/works?query.bibliographic=zero+trust+architecture&filter=from-pub-date:2024-01-01,type:journal-article&select=DOI,title,author,published,container-title,is-referenced-by-count&rows=10&mailto={env:CROSSREF_MAILTO}
```

| Parameter | Syntax / Options | Purpose |
| :--- | :--- | :--- |
| **`query.<field>`** | `query.bibliographic`, `query.title`, `query.author`, `query.container-title`, `query.affiliation` | Field-targeted metadata search (prefer over bare `query=`). |
| **`filter`** | Comma-separated `key:value` (`from-pub-date:YYYY-MM-DD`, `until-pub-date:YYYY-MM-DD`, `type:journal-article`, `has-full-text:true`, `has-license:true`, `issn:<issn>`) | Structured faceting. |
| **`select`** | Comma-separated fields (`DOI,title,author,published,container-title,URL`) | Reduces response payload size and token usage. |
| **`rows`** / **`offset`** | `rows=1..1000` (default `20`), `offset` <= `10000` | Basic pagination. |
| **`cursor`** | `cursor=*` then `message.next-cursor` | Deep pagination past 10,000 records. |
| **`mailto`** | `{env:CROSSREF_MAILTO}` | Routes requests to the Polite Pool. |

---

## 2. DOAJ Open Access API (Directory of Open Access Journals)

DOAJ indexes peer-reviewed, fully open-access journals worldwide and exposes an Elasticsearch-backed REST API (no key needed for read queries).

- **Search articles:** `GET https://doaj.org/api/v4/search/articles/<url_encoded_query>?page=1&pageSize=10`
- **Search journals:** `GET https://doaj.org/api/v4/search/journals/<url_encoded_query>?page=1&pageSize=10`
- **Query syntax:** Lucene/Elasticsearch string supporting uppercase `AND`, `OR`, `NOT`, parentheses `()`, wildcards `*`, and `bibjson.*` field prefixes:
  - `bibjson.title:"open science" AND bibjson.year:[2023 TO 2026]`
  - `bibjson.journal.language:PT AND bibjson.subject.term:"Computer Science"`
  - `doi:10.1590/...`

---

## 3. SciELO & BDTD (Latin American & Lusophone Literature)

### A. SciELO (Scientific Electronic Library Online)
SciELO indexes peer-reviewed open-access journals across Brazil, Latin America, Spain, Portugal, and South Africa.
- **Search portal (`search.scielo.org`):** Supports uppercase Boolean operators **`AND`**, **`OR`**, **`NOT`**, parentheses `(...)`, exact quotes `"..."`, and truncation (`*` or `$`).
- **Field prefixes & bilingual strategy:** Combine English and Portuguese/Spanish synonyms (and DeCS/MeSH descriptors for health sciences), e.g., `("inteligencia artificial" OR "artificial intelligence") AND ("privacidade" OR "privacy")` with collection/language filters (`la:("pt" OR "en")`, `year_cluster:("2024" OR "2025")`).
- **Programmatic access:** SciELO exposes structured metadata via the **ArticleMeta API** (`articlemeta.scielo.org/api/v1/`) and indexes its DOIs (`10.1590/...`) into **Crossref** and **OpenAlex**—meaning programmatic queries via Crossref (`prefix:10.1590`) or OpenAlex (`primary_location.source.host_organization`) reliably recover SciELO Brazil articles in JSON.

### B. BDTD (Brazilian Digital Library of Theses and Dissertations)
BDTD (`bdtd.ibict.br`, maintained by IBICT) aggregates Brazilian graduate theses and dissertations:
- **Search syntax:** Supports uppercase `AND`, `OR`, `NOT`, exact `"phrases"`, and facets by author, advisor, institution, language, degree level (master's vs. doctoral), and defense year.
- **Programmatic / OAI-PMH harvesting:** Expose/harvest records via OAI-PMH (`verb=ListRecords&metadataPrefix=oai_dc`) or query BDTD's VuFind search parameters (`lookfor=<query>&type=AllFields&filter[]=publishDate:...`).

---

## 4. Query Pitfalls (`❌ BROKEN` vs `✅ CORRECT`)

- **Using bare `query=` in Crossref when checking a specific title or citation:**
  - ❌ BROKEN: `/works?query=Attention+Is+All+You+Need` (broad match across all fields including references, returning noisy hits).
  - ✅ CORRECT: `/works?query.title="Attention+Is+All+You+Need"&rows=5&select=DOI,title,author,published` (or `/works/<doi>` when the DOI is known).
- **Deep paging DOAJ beyond 1,000 results:**
  - ❌ BROKEN: Requesting `page=101&pageSize=20` on DOAJ `/api/v4/search/articles/` (hits Elasticsearch deep-paging window limits).
  - ✅ CORRECT: Partition broad systematic searches by `bibjson.year` slices (e.g., year-by-year) to stay within the 1,000-record window per query.
- **Searching SciELO or BDTD in English only for regional topics:**
  - ❌ BROKEN: Querying only English keywords on SciELO/BDTD when investigating Brazilian legislation, public health, or regional studies (misses Portuguese-only titles/abstracts).
  - ✅ CORRECT: Construct bilingual `OR` blocks pairing Portuguese and English terms (plus Spanish for pan-Latin American reviews).
- **Lowercase boolean operators on SciELO / DOAJ:**
  - ❌ BROKEN: `dengue or zika and brazil`
  - ✅ CORRECT: `(dengue OR zika) AND brazil` (always uppercase `AND`, `OR`, `NOT`).

---

## 5. Pagination & Rate Limits

- **Crossref:** Anonymous public pool has strict dynamic limits; always pass `mailto={env:CROSSREF_MAILTO}` for the Polite Pool and respect `X-Rate-Limit-Limit` / `X-Rate-Limit-Interval` headers. Use `cursor=*` for > 10,000 works.
- **DOAJ:** Keep request rate modest (<= 2 req/s) and partition queries by `bibjson.year` to stay under the ~1,000-result paging cap.
- **SciELO / BDTD:** Respect `robots.txt` and avoid high-concurrency scraping of web portals; prefer Crossref (`filter=prefix:10.1590`) / OpenAlex / ArticleMeta API / OAI-PMH for bulk metadata retrieval.

---

## Version Sources

- Crossref REST API Documentation: `https://api.crossref.org/swagger-ui/index.html` and `https://www.crossref.org/documentation/retrieve-metadata/rest-api/` (resolved 2026-12-15)
- DOAJ API v4 Documentation: `https://doaj.org/api/v4/docs` (resolved 2026-12-15)
- SciELO Documentation & ArticleMeta API: `https://scielo.readthedocs.io/` and `https://github.com/scieloorg/articles_meta` (resolved 2026-12-15)
- BDTD / IBICT Portal: `https://bdtd.ibict.br/` (resolved 2026-12-15)

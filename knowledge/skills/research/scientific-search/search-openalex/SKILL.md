---
name: search-openalex
description: >-
  Guides OpenAlex REST API queries (api.openalex.org/works) using search=,
  structured filter= facets, sort=, select= field projection to reduce token
  load, cursor pagination (cursor=*), and polite-pool identification via
  mailto= or API key.
---

# OpenAlex REST API Search

High-recall, structured scholarly literature discovery using the **OpenAlex REST API** (`https://api.openalex.org`), covering 250M+ works, authors, institutions, topics, and open-access locations across all disciplines.

## Sibling Disambiguation

- **Latest unrefereed physics/CS/math preprints by submission timestamp**: use [search-arxiv](../search-arxiv/SKILL.md).
- **One-sentence TLDR summaries and Semantic Scholar citation/reference endpoints**: use [search-semantic-scholar](../search-semantic-scholar/SKILL.md).
- **Biomedical MeSH queries and PMC full-text XML**: use [search-pubmed-epmc](../search-pubmed-epmc/SKILL.md).
- **Publisher-deposited DOI metadata, DOAJ, and SciELO/BDTD**: use [search-crossref-scielo](../search-crossref-scielo/SKILL.md).
- **Systematic review methodology and provenance tracking**: use [academic-scientific-research](../../../domains/academic/academic-scientific-research/SKILL.md) and [scientific-data-retrieval](../../../domains/academic/scientific-data-retrieval/SKILL.md).

---

## 1. Core Endpoints & Polite Pool Identification

- **Works search:** `GET https://api.openalex.org/works`
- **Direct entity lookup:** `GET https://api.openalex.org/works/W2741809807` or `GET https://api.openalex.org/works/https://doi.org/<doi>`
- **Other entity types:** `/authors`, `/sources`, `/institutions`, `/topics`, `/publishers`, `/funders`.
- **Polite Pool & API Key:** Always include `mailto={env:OPENALEX_MAILTO}` (or a `User-Agent` containing a contact email) to enter the faster **Polite Pool**. For higher daily throughput and deep cursor paging beyond page 1, also pass `api_key={env:OPENALEX_API_KEY}`.

```http
GET https://api.openalex.org/works?search=retrieval+augmented+generation&filter=publication_year:2024-2026,is_oa:true,type:article&sort=cited_by_count:desc&select=id,doi,display_name,publication_year,cited_by_count,open_access&per-page=10&mailto={env:OPENALEX_MAILTO}
```

---

## 2. Query Parameters & Filter Syntax

| Parameter | Syntax / Options | Purpose |
| :--- | :--- | :--- |
| **`search`** | Full-text string (supports uppercase `AND`, `OR`, `NOT` and `"phrase"`) | Searches title, abstract, fulltext (when indexed), and keywords; defaults sort to `relevance_score:desc`. |
| **`filter`** | Comma-separated `key:value` pairs | Structured faceting: `,` = AND, `\|` = OR (within same key), `!` = NOT, `>`, `<`, `>=`, `<=` for numeric ranges. |
| **`sort`** | `field` or `field:desc` | Orders by `cited_by_count:desc`, `publication_date:desc`, `relevance_score:desc`. |
| **`select`** | Comma-separated root-level fields | **Critical for token savings**: returns only requested attributes (e.g., `id,doi,display_name,publication_year,cited_by_count,primary_location,open_access`). |
| **`per-page`** | Integer `1`–`100` (default `25`) | Results per page. |
| **`page`** | Integer (max depth `page * per-page <= 10000`) | Basic offset pagination. |
| **`cursor`** | `cursor=*` then `meta.next_cursor` | Deep pagination past 10,000 results. |

### High-Value Work Filters (`filter=`)

| Filter Key | Example | Meaning |
| :--- | :--- | :--- |
| **`publication_year`** | `publication_year:2024` or `publication_year:>2022` | Exact year or inequality. |
| **`from_publication_date` / `to_publication_date`** | `from_publication_date:2025-01-01` | ISO date bounds. |
| **`is_oa`** | `is_oa:true` | Open-access works only. |
| **`cited_by_count`** | `cited_by_count:>50` | Minimum citation threshold. |
| **`type`** | `type:article\|review` or `type:!paratext` | Crossref/OpenAlex work type. |
| **`doi`** | `doi:10.1038/s41586-021-03819-2` | Exact DOI match. |
| **`authorships.author.id`** | `authorships.author.id:A5023888391` | Works by canonical OpenAlex Author ID. |
| **`authorships.institutions.id`** | `authorships.institutions.id:I27837315` | Works affiliated with an institution. |
| **`primary_topic.id`** | `primary_topic.id:T10028` | Filter by OpenAlex Topic ID (replaces deprecated Concepts). |
| **`title.search` / `abstract.search`** | `title.search:"zero trust"` | Field-scoped text search inside `filter=`. |
| **`cites`** / **`cited_by`** | `cites:W2741809807` | Forward snowballing (works citing a seed OpenAlex ID). |

---

## 3. Query Pitfalls (`❌ BROKEN` vs `✅ CORRECT`)

- **Omitting `select=` on agent queries:**
  - ❌ BROKEN: Fetching `/works?search=crispr&per-page=25` without `select=` (each work includes a huge `abstract_inverted_index`, full `referenced_works` arrays, and nested institution graphs, wasting tens of thousands of tokens).
  - ✅ CORRECT: Always pass `select=id,doi,display_name,publication_year,cited_by_count,open_access,primary_location` for screening, and fetch `abstract_inverted_index` only for shortlisted works.
- **Passing nested sub-fields to `select=`:**
  - ❌ BROKEN: `select=id,authorships.author.display_name` (OpenAlex `select=` only accepts root-level attributes and returns `400 Bad Request` on nested paths).
  - ✅ CORRECT: `select=id,authorships` (select the root field, then parse needed subkeys).
- **Sorting by `relevance_score:desc` without `search=`:**
  - ❌ BROKEN: `/works?filter=publication_year:2025&sort=relevance_score:desc` (errors because `relevance_score` only exists when a `search` parameter is present).
  - ✅ CORRECT: Use `sort=cited_by_count:desc` or `sort=publication_date:desc` when querying with `filter=` only.
- **Using `page=` past 10,000 results:**
  - ❌ BROKEN: `page=101&per-page=100` (fails at the 10,000-result basic paging ceiling).
  - ✅ CORRECT: Start with `cursor=*` and feed `meta.next_cursor` into subsequent requests until `next_cursor` is `null`.

---

## 4. Pagination & Rate Limits

- **Basic vs. Cursor Pagination:** Use `page` + `per-page` for top-N exploratory screening (<= 10,000 records). Use `cursor=*` for systematic harvesting; deep cursor pagination beyond the first page requires `api_key={env:OPENALEX_API_KEY}`.
- **Rate limits:** Always supply `mailto={env:OPENALEX_MAILTO}` for the Polite Pool; supply `api_key={env:OPENALEX_API_KEY}` for higher daily quotas. Honor `HTTP 429` with exponential backoff. For full-corpus dumps, use the official OpenAlex S3 Snapshot rather than paging the REST API.

---

## Version Sources

- OpenAlex API Overview & Authentication/Polite Pool: `https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication` (resolved 2026-12-15)
- OpenAlex Works Filter, Search, Sort & Select Reference: `https://docs.openalex.org/api-entities/works/filter-works` (resolved 2026-12-15)
- OpenAlex Paging & Cursor Reference: `https://docs.openalex.org/how-to-use-the-api/get-lists-of-entities/paging` (resolved 2026-12-15)

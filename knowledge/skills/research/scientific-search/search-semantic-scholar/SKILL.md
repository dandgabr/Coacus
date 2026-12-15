---
name: search-semantic-scholar
description: >-
  Guides Semantic Scholar Academic Graph API (graph/v1) queries for relevance
  and bulk paper search, citation/reference snowballing, sparse fields=
  projection (tldr, citationCount, openAccessPdf), venue/year/fieldsOfStudy
  filtering, and x-api-key rate-limit handling.
---

# Semantic Scholar Academic Graph API

Citation-graph exploration, AI-generated TLDR screening, and open-access PDF discovery via the **Semantic Scholar Academic Graph API** (`https://api.semanticscholar.org/graph/v1`).

## Sibling Disambiguation

- **Broad multidisciplinary faceting (institutions, funders, topics) without strict key quotas**: use [search-openalex](../search-openalex/SKILL.md).
- **Latest unrefereed CS/physics/math preprints by exact submission date**: use [search-arxiv](../search-arxiv/SKILL.md).
- **Biomedical MeSH indexing and full-text PMC XML**: use [search-pubmed-epmc](../search-pubmed-epmc/SKILL.md).
- **Authoritative DOI metadata, DOAJ, and SciELO/BDTD**: use [search-crossref-scielo](../search-crossref-scielo/SKILL.md).
- **Systematic review methodology and snowballing protocol**: use [academic-scientific-research](../../../domains/academic/academic-scientific-research/SKILL.md) and [scientific-data-retrieval](../../../domains/academic/scientific-data-retrieval/SKILL.md).

---

## 1. Core Endpoints & Authentication

- **Base URL:** `https://api.semanticscholar.org/graph/v1`
- **Authentication header (case-sensitive):** `x-api-key: {env:S2_API_KEY}` (strongly recommended; unauthenticated requests share a congested public pool prone to `HTTP 429`).

| Endpoint | Purpose | Pagination |
| :--- | :--- | :--- |
| **`GET /paper/search`** | Relevance-ranked keyword/phrase search (top 1,000 cap). | `offset` + `limit` (max `100`) |
| **`GET /paper/search/bulk`** | Boolean/bulk search without the 1,000-result cap (supports `+`, `-`, `\|`, `"..."`). | `token` (continuation token) |
| **`GET /paper/{paper_id}`** | Single paper lookup by S2 ID, `DOI:<doi>`, `ARXIV:<id>`, `PMID:<id>`, `CorpusId:<id>`. | N/A |
| **`GET /paper/{paper_id}/citations`** | **Forward snowballing**: papers that cite `{paper_id}`. | `offset` + `limit` (max `1000`) |
| **`GET /paper/{paper_id}/references`** | **Backward snowballing**: papers cited by `{paper_id}`. | `offset` + `limit` (max `1000`) |

```http
GET https://api.semanticscholar.org/graph/v1/paper/search?query=prompt+injection+defense&year=2024-2026&fieldsOfStudy=Computer+Science&openAccessPdf&limit=10&fields=paperId,title,year,venue,citationCount,influentialCitationCount,tldr,openAccessPdf,externalIds
x-api-key: {env:S2_API_KEY}
```

---

## 2. Filters & Sparse `fields=` Projection

### A. Filter Query Parameters

| Parameter | Syntax / Example | Description |
| :--- | :--- | :--- |
| **`query`** | String | Search terms (in `/paper/search/bulk`, supports `+required`, `-excluded`, `\|` OR, `"phrase"`). |
| **`year`** | `2025`, `2023-2026`, `2024-`, `-2020` | Exact year or inclusive publication year range. |
| **`venue`** | Comma-separated (e.g., `NeurIPS,ICML,ACL`) | Restricts to matching publication venues. |
| **`fieldsOfStudy`** | Comma-separated (e.g., `Computer Science,Medicine`) | Restricts by Semantic Scholar discipline tags. |
| **`openAccessPdf`** | Flag parameter (no value needed: `&openAccessPdf`) | Returns only papers with an indexed open-access PDF URL. |
| **`minCitationCount`** | Integer (e.g., `minCitationCount=20`) | Filters out papers below a citation floor. |
| **`publicationTypes`** | Comma-separated (`JournalArticle`, `Conference`, `Review`) | Filters by publication type. |

### B. Essential `fields=` Values (Token Economy)
By default, Semantic Scholar returns only `paperId` and `title`. Request only the fields required for the current review phase:
- **Screening pass:** `paperId,title,year,venue,citationCount,influentialCitationCount,tldr,openAccessPdf,externalIds`
- **Eligibility pass:** add `abstract,authors`
- **Snowballing endpoints (`/citations`, `/references`):** prefix fields with `citingPaper.` or `citedPaper.` (or rely on the endpoint's nested object keys such as `contexts,intents,isInfluential,citingPaper.title,citingPaper.year,citingPaper.externalIds`).

---

## 3. Query Pitfalls (`❌ BROKEN` vs `✅ CORRECT`)

- **Using `/paper/search` for boolean operators or harvests > 1,000 papers:**
  - ❌ BROKEN: `/paper/search?query=(RAG|retrieval)+-survey&offset=1100` (relevance search ignores bulk boolean operators and errors past offset 1,000).
  - ✅ CORRECT: Switch to `/paper/search/bulk` with `token` pagination for boolean expressions and large harvests.
- **Omitting `fields=` and expecting abstracts, DOIs, or TLDRs:**
  - ❌ BROKEN: `GET /paper/search?query=transformers` (returns only `paperId` and `title`).
  - ✅ CORRECT: Explicitly declare `fields=title,year,tldr,citationCount,openAccessPdf,externalIds`.
- **Passing raw DOI without the `DOI:` prefix in `/paper/{paper_id}`:**
  - ❌ BROKEN: `/paper/10.1145/3292500.3330701` (ambiguous path segments).
  - ✅ CORRECT: `/paper/DOI:10.1145/3292500.3330701` (similarly `ARXIV:1706.03762`, `PMID:34265844`).
- **Relying on `tldr` as evidence for factual synthesis:**
  - ❌ BROKEN: Citing claims directly from `tldr.text` without verifying the paper's abstract or full text (`tldr` is a machine-generated one-sentence summary meant solely for rapid triage).
  - ✅ CORRECT: Use `tldr` to decide whether to inspect the paper, then verify claims against the primary text via `openAccessPdf.url` or DOI.

---

## 4. Pagination & Rate Limits

- **Rate limits:** Unauthenticated requests share a global pool and frequently hit `HTTP 429 Too Many Requests`. Authenticated keys (`x-api-key: {env:S2_API_KEY}`) receive a dedicated per-key allowance (commonly starting at **1 request/second** on standard keys). Pace requests at <= 1 req/s and apply exponential backoff with jitter on `429` or `5xx`.
- **Pagination:**
  - `/paper/search`, `/citations`, `/references`: advance `offset` by `limit` until `next` is absent.
  - `/paper/search/bulk`: pass the returned `token` query parameter on the next call until `token` is `null`.

---

## Version Sources

- Semantic Scholar Academic Graph API Reference: `https://api.semanticscholar.org/api-docs/graph` (resolved 2026-12-15)
- Semantic Scholar API Overview & Rate Limits: `https://www.semanticscholar.org/product/api` (resolved 2026-12-15)

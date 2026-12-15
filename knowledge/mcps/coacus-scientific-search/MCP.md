---
name: coacus-scientific-search
description: >-
  Searches academic and scientific literature across arXiv, OpenAlex, Semantic
  Scholar, Europe PMC / PubMed, Crossref, DOAJ, and SciELO over stdio using only
  the Python standard library. Use when literature review or citation verification
  requires compact, token-bounded bibliographic records.
transport: stdio
command: python3
args:
  - scripts/coacus_scientific_search_mcp.py
env_vars:
  - OPENALEX_MAILTO
  - S2_API_KEY
  - CROSSREF_MAILTO
capabilities:
  tools: true
  resources: false
  prompts: false
requires:
  - Python 3.10+
docs: https://modelcontextprotocol.io/specification
author: Coacus
license: MIT
version: 1.0.0
---

# Coacus Scientific Search MCP

The stdio server exposes token-bounded academic and scientific literature search
across six scholarly APIs using only the Python 3.10+ standard library. Every
tool bounds result counts to at most 10 records, truncates abstract snippets to
350 characters, normalizes bibliographic fields (`id`, `title`, `authors`, `year`,
`venue`, `doi`, `url`, `abstract_snippet`, `open_access`), and enforces
`http`/`https` URL schemes.

## Tools

- `search_arxiv`: query the arXiv Atom XML API with optional category and sort
  filters.
- `search_openalex`: query OpenAlex works with field projection and optional
  polite-pool `{env:OPENALEX_MAILTO}` identification.
- `search_semantic_scholar`: query Semantic Scholar Graph API papers with
  optional `{env:S2_API_KEY}` authentication, year filters, and open-access
  filtering.
- `search_pubmed_epmc`: query Europe PMC / PubMed core JSON records with optional
  open-access filtering.
- `search_crossref`: query Crossref works by keywords or exact DOI lookup with
  optional `{env:CROSSREF_MAILTO}` or `{env:OPENALEX_MAILTO}` polite User-Agent.
- `search_doaj_scielo`: query DOAJ or SciELO open-access journal articles.

## Configuration

All backends work without credentials. Setting `{env:OPENALEX_MAILTO}`,
`{env:CROSSREF_MAILTO}`, and `{env:S2_API_KEY}` enables polite-pool routing and
higher rate limits where supported.

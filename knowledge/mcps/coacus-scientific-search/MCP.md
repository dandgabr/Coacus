---
name: coacus-scientific-search
description: >-
  Searches arXiv, OpenAlex, Crossref, and SciELO Brazil over
  stdio using only the Python standard library. Use when literature review or
  citation verification requires compact bibliographic records.
transport: stdio
command: python3
args:
  - scripts/coacus_scientific_search_mcp.py
env_vars:
  - OPENALEX_MAILTO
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
using only the Python 3.10+ standard library. Every
tool bounds result counts to at most 10 records, truncates abstract snippets to
350 characters, normalizes bibliographic fields (`id`, `title`, `authors`, `year`,
`venue`, `doi`, `url`, `abstract_snippet`, `open_access`), and enforces
`http`/`https` URL schemes.

## Tools

- `search_arxiv`: query the arXiv Atom XML API with optional category and sort
  filters.
- `search_openalex`: query OpenAlex works with field projection and optional
  polite-pool `{env:OPENALEX_MAILTO}` identification.
- `search_crossref`: query Crossref works by keywords or exact DOI lookup with
  optional `{env:CROSSREF_MAILTO}` or `{env:OPENALEX_MAILTO}` polite User-Agent.
- `search_scielo`: query Crossref for journal articles under SciELO Brazil's DOI
  prefix `10.1590`. These responses include
  `metadata_provider: crossref` and cover only that prefix. The `open_access`
  flag reflects Crossref's license metadata, which may be missing for open articles.

## Configuration

Set `{env:OPENALEX_MAILTO}` or `{env:CROSSREF_MAILTO}` to identify requests to
those services.

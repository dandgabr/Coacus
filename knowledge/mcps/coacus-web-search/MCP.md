---
name: coacus-web-search
description: >-
  Searches the open web through SearXNG, Brave Search, DuckDuckGo, Marginalia
  Search, and Wikipedia over stdio using only the Python standard library. Use
  when web research requires compact, token-bounded results across multiple
  independent search backends.
transport: stdio
command: python3
args:
  - scripts/coacus_web_search_mcp.py
env_vars:
  - SEARXNG_URL
  - BRAVE_API_KEY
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

# Coacus Web Search MCP

The stdio server exposes token-bounded web search across five open or API-backed
search engines using only the Python 3.10+ standard library. Every tool bounds
result counts to at most 10 items, truncates snippets to 280 characters, enforces
`http`/`https` URL schemes, and marks responses with `untrusted_content: true`.

## Tools

- `search_searxng`: query a configured SearXNG JSON endpoint using `{env:SEARXNG_URL}`.
- `search_brave`: query the Brave Search Web API using `{env:BRAVE_API_KEY}`.
- `search_duckduckgo`: query DuckDuckGo HTML results with automatic rate-limit
  and CAPTCHA detection (never attempts to bypass challenges).
- `search_marginalia`: query the Marginalia Search public API for independent,
  non-commercial web pages.
- `fetch_wikipedia`: query Wikipedia OpenSearch and REST page summaries for
  compact encyclopedic grounding.

## Configuration

Set `{env:SEARXNG_URL}` to the base URL of a SearXNG instance with JSON output
enabled, and `{env:BRAVE_API_KEY}` to a Brave Search API subscription token when
using those respective backends. DuckDuckGo, Marginalia, and Wikipedia require no
credentials.

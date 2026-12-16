---
name: coacus-web-search
description: >-
  Searches DuckDuckGo Lite and Wikipedia over stdio using only the Python
  standard library. Use when web research requires compact, token-bounded
  results or encyclopedic summaries.
transport: stdio
command: python3
args:
  - scripts/coacus_web_search_mcp.py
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

The stdio server exposes token-bounded web search through DuckDuckGo Lite and
Wikipedia using only the Python 3.10+ standard library. Every tool bounds
result counts to at most 10 items, truncates snippets to 280 characters, enforces
`http`/`https` URL schemes, and marks responses with `untrusted_content: true`.

## Tools

- `search_duckduckgo`: query [DuckDuckGo Lite](https://safe.duckduckgo.com/duckduckgo-help-pages/features/non-javascript) with automatic rate-limit
  and CAPTCHA detection (never attempts to bypass challenges).
- `fetch_wikipedia`: query Wikipedia OpenSearch and REST page summaries for
  compact encyclopedic grounding.

## Configuration

DuckDuckGo Lite and Wikipedia require no credentials.

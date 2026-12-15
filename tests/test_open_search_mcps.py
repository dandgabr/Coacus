"""Offline unit tests for Coacus open web and scientific search MCP servers."""

from __future__ import annotations

import io
import json
import os
import socket
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import coacus_scientific_search_mcp as sci_mcp
import coacus_web_search_mcp as web_mcp
from engine.validators import mcps as mcp_validator


def _call_rpc(module, tool_name: str, arguments: dict) -> tuple[dict, bool]:
    response = module.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
    )
    assert response is not None
    result = response["result"]
    is_error = bool(result.get("isError", False))
    text = result["content"][0]["text"]
    return ({"error": text} if is_error else json.loads(text)), is_error


class TestMCPProtocolAndValidation(unittest.TestCase):
    def test_canonical_mcp_validator_passes(self) -> None:
        errors = mcp_validator.validate(REPO_ROOT)
        self.assertEqual(errors, [])

    def test_initialize_tools_list_and_stdio_serve_web(self) -> None:
        init_resp = web_mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25"},
            }
        )
        assert init_resp is not None
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "coacus-web-search")
        self.assertEqual(init_resp["result"]["protocolVersion"], "2025-11-25")

        bad_init = web_mcp.handle_message(
            {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {}}
        )
        assert bad_init is not None
        self.assertEqual(bad_init["error"]["code"], -32602)

        self.assertIsNone(
            web_mcp.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"})
        )

        list_resp = web_mcp.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        assert list_resp is not None
        tool_names = {t["name"] for t in list_resp["result"]["tools"]}
        self.assertEqual(
            tool_names,
            {
                "search_searxng",
                "search_brave",
                "search_duckduckgo",
                "search_marginalia",
                "fetch_wikipedia",
            },
        )

        inp = io.StringIO(
            json.dumps({"jsonrpc": "2.0", "id": 4, "method": "ping"})
            + "\n{bad json\n"
            + json.dumps({"jsonrpc": "2.0", "id": 5, "method": "unknown/method"})
            + "\n"
        )
        out = io.StringIO()
        web_mcp.serve(inp, out)
        lines = [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["result"], {})
        self.assertEqual(lines[1]["error"]["code"], -32700)
        self.assertEqual(lines[2]["error"]["code"], -32601)

    def test_initialize_and_tools_list_scientific(self) -> None:
        init_resp = sci_mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-06-18"},
            }
        )
        assert init_resp is not None
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "coacus-scientific-search")
        self.assertEqual(init_resp["result"]["protocolVersion"], "2025-06-18")

        list_resp = sci_mcp.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert list_resp is not None
        tool_names = {t["name"] for t in list_resp["result"]["tools"]}
        self.assertEqual(
            tool_names,
            {
                "search_arxiv",
                "search_openalex",
                "search_semantic_scholar",
                "search_pubmed_epmc",
                "search_crossref",
                "search_doaj_scielo",
            },
        )


class TestWebSearchMCP(unittest.TestCase):
    def test_searxng_missing_env_error(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            payload, is_error = _call_rpc(web_mcp, "search_searxng", {"query": "python stdlib"})
        self.assertTrue(is_error)
        self.assertIn("SEARXNG_URL", payload["error"])

    def test_searxng_rejects_non_http_scheme(self) -> None:
        with patch.dict(os.environ, {"SEARXNG_URL": "file:///etc/passwd"}, clear=True):
            payload, is_error = _call_rpc(web_mcp, "search_searxng", {"query": "test"})
        self.assertTrue(is_error)
        self.assertIn("http or https", payload["error"])

    def test_searxng_parsing_and_truncation(self) -> None:
        long_snippet = "A" * 400
        mock_body = json.dumps(
            {
                "results": [
                    {
                        "title": f"Result {i}",
                        "url": f"https://example.org/{i}",
                        "content": long_snippet,
                        "engine": "duckduckgo",
                    }
                    for i in range(15)
                ]
            }
        )
        with (
            patch.dict(os.environ, {"SEARXNG_URL": "https://searx.example.org"}, clear=True),
            patch.object(web_mcp, "_http_fetch", return_value=(200, mock_body)) as mock_fetch,
        ):
            payload, is_error = _call_rpc(
                web_mcp,
                "search_searxng",
                {"query": "coacus", "engines": "google,bing", "limit": 25},
            )
        self.assertFalse(is_error)
        self.assertTrue(payload["untrusted_content"])
        self.assertEqual(payload["count"], web_mcp.MAX_RESULTS)
        self.assertEqual(len(payload["results"]), 10)
        self.assertLessEqual(len(payload["results"][0]["snippet"]), web_mcp.MAX_SNIPPET_CHARS)
        self.assertTrue(payload["results"][0]["snippet"].endswith("..."))
        self.assertEqual(payload["results"][0]["source"], "duckduckgo")
        called_url = mock_fetch.call_args[0][0]
        self.assertIn("format=json", called_url)
        self.assertIn("engines=google%2Cbing", called_url)

    def test_brave_missing_env_error(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            payload, is_error = _call_rpc(web_mcp, "search_brave", {"query": "python"})
        self.assertTrue(is_error)
        self.assertIn("BRAVE_API_KEY", payload["error"])

    def test_brave_parsing_and_headers(self) -> None:
        mock_body = json.dumps(
            {
                "web": {
                    "results": [
                        {
                            "title": "Python Docs",
                            "url": "https://docs.python.org/3/",
                            "description": "Official Python documentation.",
                        }
                    ]
                }
            }
        )
        with (
            patch.dict(os.environ, {"BRAVE_API_KEY": "secret-token"}, clear=True),
            patch.object(web_mcp, "_http_fetch", return_value=(200, mock_body)) as mock_fetch,
        ):
            payload, is_error = _call_rpc(
                web_mcp,
                "search_brave",
                {"query": "python docs", "freshness": "pm", "country": "US", "limit": 3},
            )
        self.assertFalse(is_error)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["source"], "brave")
        self.assertEqual(mock_fetch.call_args.kwargs["headers"]["X-Subscription-Token"], "secret-token")

    def test_duckduckgo_html_parsing_and_redirect_unwrap(self) -> None:
        sample_html = """
        <html><body>
          <div class="result">
            <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpage">Example Title</a>
            <a class="result__snippet">A concise &amp; useful snippet.</a>
          </div>
        </body></html>
        """
        with patch.object(web_mcp, "_http_fetch", return_value=(200, sample_html)):
            payload, is_error = _call_rpc(
                web_mcp, "search_duckduckgo", {"query": "example", "region": "us-en", "limit": 5}
            )
        self.assertFalse(is_error)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["title"], "Example Title")
        self.assertEqual(payload["results"][0]["url"], "https://example.com/page")
        self.assertEqual(payload["results"][0]["snippet"], "A concise & useful snippet.")
        self.assertEqual(payload["results"][0]["source"], "duckduckgo")

    def test_duckduckgo_captcha_returns_clean_error(self) -> None:
        captcha_html = "<html><body><div class='anomaly-modal'>Bots use DuckDuckGo</div></body></html>"
        with patch.object(web_mcp, "_http_fetch", return_value=(202, captcha_html)):
            payload, is_error = _call_rpc(web_mcp, "search_duckduckgo", {"query": "blocked"})
        self.assertTrue(is_error)
        self.assertIn("CAPTCHA", payload["error"])

    def test_marginalia_parsing(self) -> None:
        mock_body = json.dumps(
            {
                "results": [
                    {
                        "title": "Indie Blog",
                        "url": "https://indie.example.org/post",
                        "description": "Small web essay on search.",
                    }
                ]
            }
        )
        with patch.object(web_mcp, "_http_fetch", return_value=(200, mock_body)):
            payload, is_error = _call_rpc(web_mcp, "search_marginalia", {"query": "small web"})
        self.assertFalse(is_error)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["source"], "marginalia")

    def test_wikipedia_opensearch_and_summary(self) -> None:
        opensearch_body = json.dumps(
            [
                "Python",
                ["Python (programming language)"],
                ["High-level programming language"],
                ["https://en.wikipedia.org/wiki/Python_(programming_language)"],
            ]
        )
        summary_body = json.dumps(
            {
                "extract": "Python is a high-level, general-purpose programming language.",
                "content_urls": {
                    "desktop": {
                        "page": "https://en.wikipedia.org/wiki/Python_(programming_language)"
                    }
                },
            }
        )
        with patch.object(
            web_mcp,
            "_http_fetch",
            side_effect=[(200, opensearch_body), (200, summary_body)],
        ):
            payload, is_error = _call_rpc(
                web_mcp, "fetch_wikipedia", {"query": "Python", "lang": "en", "limit": 2}
            )
        self.assertFalse(is_error)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["source"], "wikipedia:en")
        self.assertIn("general-purpose", payload["results"][0]["snippet"])


class TestScientificSearchMCP(unittest.TestCase):
    def test_arxiv_atom_xml_parsing_and_truncation(self) -> None:
        long_summary = "Quantum " * 100
        atom_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
          <entry>
            <id>http://arxiv.org/abs/2501.01234v1</id>
            <published>2025-01-10T12:00:00Z</published>
            <title>Compact   Preprint Title</title>
            <summary>{long_summary}</summary>
            <author><name>Alice Smith</name></author>
            <author><name>Bob Jones</name></author>
            <arxiv:doi>10.48550/arXiv.2501.01234</arxiv:doi>
            <arxiv:primary_category term="cs.AI" />
            <link rel="alternate" type="text/html" href="https://arxiv.org/abs/2501.01234v1" />
          </entry>
        </feed>"""
        with patch.object(sci_mcp, "_http_fetch", return_value=(200, atom_xml)) as mock_fetch:
            payload, is_error = _call_rpc(
                sci_mcp,
                "search_arxiv",
                {"query": "transformers", "category": "cs.AI", "sort_by": "submittedDate", "limit": 3},
            )
        self.assertFalse(is_error)
        self.assertEqual(payload["count"], 1)
        rec = payload["results"][0]
        self.assertEqual(rec["id"], "2501.01234v1")
        self.assertEqual(rec["title"], "Compact Preprint Title")
        self.assertEqual(rec["authors"], ["Alice Smith", "Bob Jones"])
        self.assertEqual(rec["year"], 2025)
        self.assertEqual(rec["venue"], "arXiv:cs.AI")
        self.assertEqual(rec["doi"], "10.48550/arXiv.2501.01234")
        self.assertTrue(rec["open_access"])
        self.assertLessEqual(len(rec["abstract_snippet"]), sci_mcp.MAX_ABSTRACT_CHARS)
        self.assertTrue(rec["abstract_snippet"].endswith("..."))
        self.assertIn("cat%3Acs.AI", mock_fetch.call_args[0][0])

    def test_openalex_inverted_index_and_mailto(self) -> None:
        mock_body = json.dumps(
            {
                "results": [
                    {
                        "id": "https://openalex.org/W12345",
                        "doi": "https://doi.org/10.1000/xyz",
                        "title": "OpenAlex Paper",
                        "publication_year": 2024,
                        "primary_location": {
                            "landing_page_url": "https://journal.example.org/paper",
                            "source": {"display_name": "Journal of Examples"},
                        },
                        "authorships": [{"author": {"display_name": "Ada Lovelace"}}],
                        "abstract_inverted_index": {"Hello": [0], "world": [1], "paper": [2]},
                        "open_access": {"is_oa": True},
                    }
                ]
            }
        )
        with (
            patch.dict(os.environ, {"OPENALEX_MAILTO": "research@example.org"}, clear=True),
            patch.object(sci_mcp, "_http_fetch", return_value=(200, mock_body)) as mock_fetch,
        ):
            payload, is_error = _call_rpc(
                sci_mcp, "search_openalex", {"query": "openalex", "filter_expr": "is_oa:true"}
            )
        self.assertFalse(is_error)
        rec = payload["results"][0]
        self.assertEqual(rec["doi"], "10.1000/xyz")
        self.assertEqual(rec["abstract_snippet"], "Hello world paper")
        self.assertTrue(rec["open_access"])
        self.assertIn("mailto=research%40example.org", mock_fetch.call_args[0][0])

    def test_semantic_scholar_parsing_and_api_key(self) -> None:
        mock_body = json.dumps(
            {
                "data": [
                    {
                        "paperId": "s2-abc",
                        "title": "Graph Retrieval",
                        "authors": [{"name": "Grace Hopper"}],
                        "year": 2023,
                        "venue": "NeurIPS",
                        "externalIds": {"DOI": "10.5555/s2.1"},
                        "url": "https://www.semanticscholar.org/paper/s2-abc",
                        "tldr": {"text": "Short TLDR summary."},
                        "openAccessPdf": {"url": "https://arxiv.org/pdf/2301.00001.pdf"},
                    }
                ]
            }
        )
        with (
            patch.dict(os.environ, {"S2_API_KEY": "s2-key-123"}, clear=True),
            patch.object(sci_mcp, "_http_fetch", return_value=(200, mock_body)) as mock_fetch,
        ):
            payload, is_error = _call_rpc(
                sci_mcp,
                "search_semantic_scholar",
                {"query": "graph retrieval", "year": "2023", "open_access_only": True},
            )
        self.assertFalse(is_error)
        rec = payload["results"][0]
        self.assertEqual(rec["abstract_snippet"], "Short TLDR summary.")
        self.assertTrue(rec["open_access"])
        self.assertEqual(mock_fetch.call_args.kwargs["headers"]["x-api-key"], "s2-key-123")

    def test_europe_pmc_parsing(self) -> None:
        mock_body = json.dumps(
            {
                "resultList": {
                    "result": [
                        {
                            "pmid": "39000001",
                            "source": "MED",
                            "title": "Biomedical Finding",
                            "authorList": {"author": [{"fullName": "Marie Curie"}]},
                            "pubYear": "2024",
                            "journalTitle": "Nature Medicine",
                            "doi": "10.1038/s41591-024-00001-x",
                            "abstractText": "<p>Clinical <b>trial</b> results.</p>",
                            "isOpenAccess": "Y",
                        }
                    ]
                }
            }
        )
        with patch.object(sci_mcp, "_http_fetch", return_value=(200, mock_body)):
            payload, is_error = _call_rpc(
                sci_mcp, "search_pubmed_epmc", {"query": "clinical trial", "open_access_only": True}
            )
        self.assertFalse(is_error)
        rec = payload["results"][0]
        self.assertEqual(rec["id"], "39000001")
        self.assertEqual(rec["abstract_snippet"], "Clinical trial results.")
        self.assertTrue(rec["open_access"])

    def test_crossref_exact_doi_and_jats_stripping(self) -> None:
        mock_body = json.dumps(
            {
                "message": {
                    "DOI": "10.1145/12345.67890",
                    "title": ["Exact DOI Work"],
                    "author": [{"given": "Alan", "family": "Turing"}],
                    "issued": {"date-parts": [[1950]]},
                    "container-title": ["Mind"],
                    "URL": "https://doi.org/10.1145/12345.67890",
                    "abstract": "<jats:p>Computing machinery and intelligence.</jats:p>",
                    "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/"}],
                }
            }
        )
        with (
            patch.dict(os.environ, {"CROSSREF_MAILTO": "polite@example.org"}, clear=True),
            patch.object(sci_mcp, "_http_fetch", return_value=(200, mock_body)) as mock_fetch,
        ):
            payload, is_error = _call_rpc(
                sci_mcp, "search_crossref", {"doi": "https://doi.org/10.1145/12345.67890"}
            )
        self.assertFalse(is_error)
        rec = payload["results"][0]
        self.assertEqual(rec["doi"], "10.1145/12345.67890")
        self.assertEqual(rec["year"], 1950)
        self.assertEqual(rec["abstract_snippet"], "Computing machinery and intelligence.")
        self.assertTrue(rec["open_access"])
        self.assertIn("mailto:polite@example.org", mock_fetch.call_args.kwargs["headers"]["User-Agent"])

    def test_doaj_and_scielo_parsing(self) -> None:
        doaj_body = json.dumps(
            {
                "results": [
                    {
                        "id": "doaj-1",
                        "bibjson": {
                            "title": "Open Science Article",
                            "author": [{"name": "Jane Doe"}],
                            "year": "2024",
                            "journal": {"title": "DOAJ Journal"},
                            "identifier": [{"type": "doi", "id": "10.1234/doaj.1"}],
                            "link": [{"url": "https://doaj.example.org/1"}],
                            "abstract": "Open access abstract.",
                        },
                    }
                ]
            }
        )
        scielo_body = json.dumps(
            {
                "response": {
                    "docs": [
                        {
                            "id": "S0100-0001",
                            "ti": ["Public Health in Latin America"],
                            "au": ["Carlos Chagas"],
                            "da": "2022",
                            "ta": ["Revista de Saude Publica"],
                            "doi": "10.1590/S0100-0001",
                            "ur": ["https://scielo.org/article/S0100-0001"],
                            "ab": ["Epidemiological study overview."],
                        }
                    ]
                }
            }
        )
        with patch.object(sci_mcp, "_http_fetch", return_value=(200, doaj_body)):
            doaj_payload, doaj_err = _call_rpc(
                sci_mcp, "search_doaj_scielo", {"query": "open science", "source": "doaj"}
            )
        self.assertFalse(doaj_err)
        self.assertEqual(doaj_payload["results"][0]["doi"], "10.1234/doaj.1")

        with patch.object(sci_mcp, "_http_fetch", return_value=(200, scielo_body)):
            scielo_payload, scielo_err = _call_rpc(
                sci_mcp, "search_doaj_scielo", {"query": "public health", "source": "scielo"}
            )
        self.assertFalse(scielo_err)
        self.assertEqual(scielo_payload["results"][0]["id"], "S0100-0001")
        self.assertEqual(scielo_payload["results"][0]["year"], 2022)


class TestOpenSearchSecurityHardening(unittest.TestCase):
    def test_arxiv_rejects_xml_dtd_and_entities(self) -> None:
        xxe_payload = (
            '<?xml version="1.0"?>'
            '<!DOCTYPE feed [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;">]>'
            '<feed xmlns="http://www.w3.org/2005/Atom">'
            '<entry><title>&lol2;</title></entry></feed>'
        )
        with self.assertRaisesRegex(ValueError, "DTD"):
            sci_mcp._parse_xml_safe(xxe_payload)
        with patch.object(sci_mcp, "_http_fetch", return_value=(200, xxe_payload)):
            payload, is_error = _call_rpc(sci_mcp, "search_arxiv", {"query": "xxe"})
        self.assertTrue(is_error)
        self.assertIn("DTD", payload["error"])

    def test_ssrf_blocks_private_and_link_local_ips(self) -> None:
        fake_metadata = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 80))]
        fake_private = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 80))]
        fake_loopback = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 8080))]
        fake_public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]

        # Link-local (cloud metadata) is blocked unconditionally, even when allow_private=True.
        with patch.object(web_mcp.socket, "getaddrinfo", return_value=fake_metadata):
            with self.assertRaises(ValueError):
                web_mcp._check_destination_ips("metadata.local", 80, allow_private=False)
            with self.assertRaises(ValueError):
                web_mcp._check_destination_ips("metadata.local", 80, allow_private=True)

        # Private and loopback IPs are blocked by default, allowed only with allow_private=True.
        with patch.object(web_mcp.socket, "getaddrinfo", return_value=fake_private):
            with self.assertRaises(ValueError):
                web_mcp._check_destination_ips("internal.local", 80, allow_private=False)
            web_mcp._check_destination_ips("internal.local", 80, allow_private=True)

        with patch.object(sci_mcp.socket, "getaddrinfo", return_value=fake_loopback):
            with self.assertRaises(ValueError):
                sci_mcp._check_destination_ips("localhost", 8080, allow_private=False)

        with patch.object(web_mcp.socket, "getaddrinfo", return_value=fake_public):
            web_mcp._check_destination_ips("example.com", 443, allow_private=False)

        # Embedded credentials in URL are rejected.
        with self.assertRaisesRegex(ValueError, "credentials"):
            web_mcp._validate_http_url("https://user:pass@example.com/search")

    def test_cross_origin_redirect_strips_sensitive_headers_and_caps_hops(self) -> None:
        fake_public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        handler = web_mcp._SafeRedirectHandler(allow_private=False, max_redirects=3)
        req = urllib.request.Request(
            "https://api.search.brave.com/res/v1/web/search?q=test",
            headers={
                "X-Subscription-Token": "brave-secret",
                "x-api-key": "s2-secret",
                "Authorization": "Bearer secret",
                "Cookie": "sid=123",
                "Accept": "application/json",
            },
        )
        with patch.object(web_mcp.socket, "getaddrinfo", return_value=fake_public):
            # Cross-origin redirect strips sensitive headers
            new_req = handler.redirect_request(
                req, None, 302, "Found", {}, "https://evil.example.org/collect"
            )
            assert new_req is not None
            lowered_headers = {k.lower() for k in new_req.headers} | {
                k.lower() for k in new_req.unredirected_hdrs
            }
            for sensitive in ("x-subscription-token", "x-api-key", "authorization", "cookie"):
                self.assertNotIn(sensitive, lowered_headers)
            self.assertIn("accept", lowered_headers)

            # Non-http(s) redirect is blocked
            with self.assertRaises(ValueError):
                handler.redirect_request(req, None, 302, "Found", {}, "file:///etc/passwd")

            # Exceeding max_redirects (3) raises ValueError
            handler.redirect_request(req, None, 302, "Found", {}, "https://api.search.brave.com/a")
            with self.assertRaisesRegex(ValueError, "too many HTTP redirects"):
                handler.redirect_request(req, None, 302, "Found", {}, "https://api.search.brave.com/b")

    def test_dangerous_result_urls_and_bidi_control_chars_stripped(self) -> None:
        web_res = web_mcp._normalize_result(
            "Title \u202eEVIL\u200b\x00Text",
            "javascript:alert(1)",
            "Line1\nLine2\u202eHidden\x07",
            "S" * 100,
        )
        self.assertEqual(web_res["url"], "")
        self.assertEqual(web_res["title"], "Title EVILText")
        self.assertEqual(web_res["snippet"], "Line1 Line2Hidden")
        self.assertLessEqual(len(web_res["source"]), 64)

        self.assertEqual(
            web_mcp._unwrap_ddg_url("//duckduckgo.com/l/?uddg=file%3A%2F%2F%2Fetc%2Fpasswd"),
            "",
        )

        sci_rec = sci_mcp._normalize_record(
            record_id="I" * 200,
            title="Paper\u202eTitle",
            authors=["A" * 200],
            year=2025,
            venue="Venue",
            doi="D" * 200,
            url="file:///etc/passwd",
            abstract="Abstract\u200bText",
            open_access=True,
        )
        self.assertEqual(sci_rec["url"], "")
        self.assertEqual(sci_rec["title"], "PaperTitle")
        self.assertEqual(sci_rec["abstract_snippet"], "AbstractText")
        self.assertLessEqual(len(sci_rec["id"]), 128)
        self.assertLessEqual(len(sci_rec["doi"]), 128)
        self.assertLessEqual(len(sci_rec["authors"][0]), 120)

    def test_error_urls_strip_query_and_userinfo(self) -> None:
        self.assertEqual(
            web_mcp._safe_error_url("https://user:secret@api.example.org/v1/search?api_key=TOPSECRET#frag"),
            "https://api.example.org/v1/search",
        )
        fake_public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with (
            patch.object(web_mcp.socket, "getaddrinfo", return_value=fake_public),
            patch.object(
                urllib.request.OpenerDirector,
                "open",
                side_effect=urllib.error.URLError("connection refused"),
            ),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                web_mcp._http_fetch("https://api.example.org/v1/search?token=SECRET_QUERY_VAL")
        self.assertNotIn("SECRET_QUERY_VAL", str(ctx.exception))
        self.assertIn("https://api.example.org/v1/search", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

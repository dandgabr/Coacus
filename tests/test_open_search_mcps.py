"""Offline unit tests for Coacus open web and scientific search MCP servers."""

from __future__ import annotations

import http.client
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

    def test_network_failures_return_tool_errors_and_keep_stdio_open(self) -> None:
        for module, tool in ((web_mcp, "search_duckduckgo"), (sci_mcp, "search_arxiv")):
            for exception, message in (
                (TimeoutError("read timed out"), "timed out"),
                (urllib.error.URLError(TimeoutError("connection timed out")), "timed out"),
                (http.client.RemoteDisconnected("peer closed"), "Network error"),
            ):
                with self.subTest(server=module.SERVER_NAME, exception=exception):
                    requests = [
                        {
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "tools/call",
                            "params": {"name": tool, "arguments": {"query": '"private query"'}},
                        },
                        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
                    ]
                    inp = io.StringIO("\n".join(map(json.dumps, requests)))
                    out = io.StringIO()
                    with (
                        patch.object(module, "_check_destination_ips"),
                        patch.object(module.urllib.request, "build_opener") as build_opener,
                    ):
                        build_opener.return_value.open.side_effect = exception
                        module.serve(inp, out)
                    failure, ping = map(json.loads, out.getvalue().splitlines())
                    self.assertTrue(failure["result"]["isError"])
                    self.assertIn(message, failure["result"]["content"][0]["text"])
                    self.assertEqual(ping, {"jsonrpc": "2.0", "id": 2, "result": {}})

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
                "search_duckduckgo",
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
                "search_crossref",
                "search_scielo",
            },
        )


class TestWebSearchMCP(unittest.TestCase):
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

    def test_duckduckgo_lite_parses_results_and_skips_sponsored_redirects(self) -> None:
        page = """
        <table>
          <tr><td><a class="result-link" href="//duckduckgo.com/y.js?ad_domain=example.com">Ad</a></td></tr>
          <tr><td class="result-snippet">Ad copy</td></tr>
          <tr><td><a class="result-link" href="https://example.com">Sponsored</a></td></tr>
          <tr class="result-sponsored"><td class="result-snippet">Sponsored copy</td></tr>
          <tr><td><a class="result-link" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fpython.org%2F">Python, g-recaptcha and unusual traffic</a></td></tr>
          <tr><td class="result-snippet">The <span>Python</span> homepage.</td></tr>
          <tr class="result-sponsored"><td><a class="result-link" href="https://example.com">Another ad</a></td></tr>
          <tr><td><a class="result-link" href="https://docs.python.org/">Python documentation</a></td></tr>
        </table>
        """
        with patch.object(web_mcp, "_http_fetch", return_value=(200, page)) as fetch:
            payload, is_error = _call_rpc(web_mcp, "search_duckduckgo", {
                "query": "python", "region": "us-en", "time_range": "y", "limit": 1,
            })
        self.assertFalse(is_error)
        self.assertEqual(fetch.call_args.args[0], "https://lite.duckduckgo.com/lite/?q=python&kl=us-en&df=y")
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["url"], "https://python.org/")
        self.assertEqual(payload["results"][0]["snippet"], "The Python homepage.")

    def test_duckduckgo_lite_detects_challenge_form_on_success_status(self) -> None:
        page = '<form id="challenge-form"></form><a class="result-link" href="https://example.org">Example</a>'
        with patch.object(web_mcp, "_http_fetch", return_value=(200, page)) as fetch:
            payload, is_error = _call_rpc(web_mcp, "search_duckduckgo", {"query": "example"})
        fetch.assert_called_once()
        self.assertTrue(is_error)
        self.assertIn("CAPTCHA", payload["error"])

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

    def test_scielo_queries_crossref_for_the_brazilian_collection(self) -> None:
        body = json.dumps({"message": {"items": [
            {"DOI": "10.1590/example", "title": ["SciELO article"]},
        ]}})
        with patch.object(sci_mcp, "_http_fetch", return_value=(200, body)) as fetch:
            payload, is_error = _call_rpc(sci_mcp, "search_scielo", {"query": "diabetes", "limit": 1})
        fetch.assert_called_once()
        url = fetch.call_args.args[0]
        self.assertTrue(url.startswith("https://api.crossref.org/works?"))
        self.assertIn("filter=prefix%3A10.1590%2Ctype%3Ajournal-article", url)
        self.assertFalse(is_error)
        self.assertEqual(payload["source"], "scielo")
        self.assertEqual(payload["metadata_provider"], "crossref")
        self.assertEqual(payload["results"][0]["doi"], "10.1590/example")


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
            "https://search.example.org/res/v1/web/search?q=test",
            headers={
                "X-Subscription-Token": "brave-secret",
                "x-api-key": "s2-secret",
                "API-Key": "marginalia-secret",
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
            for sensitive in ("x-subscription-token", "x-api-key", "api-key", "authorization", "cookie"):
                self.assertNotIn(sensitive, lowered_headers)
            self.assertIn("accept", lowered_headers)

            # Non-http(s) redirect is blocked
            with self.assertRaises(ValueError):
                handler.redirect_request(req, None, 302, "Found", {}, "file:///etc/passwd")

            # Exceeding max_redirects (3) raises ValueError
            handler.redirect_request(req, None, 302, "Found", {}, "https://search.example.org/a")
            with self.assertRaisesRegex(ValueError, "too many HTTP redirects"):
                handler.redirect_request(req, None, 302, "Found", {}, "https://search.example.org/b")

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

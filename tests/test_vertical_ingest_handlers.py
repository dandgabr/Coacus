"""Deterministic ingestion contracts at the dispatcher and parser boundaries."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from engine import dispatcher
from verticals.architecture_si.pipelines.ingest.handlers import _common, pdf


class TestIngestHandlers(unittest.TestCase):
    def setUp(self) -> None:
        dispatcher.load_handlers()
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_empty_csv_and_ragged_semicolon_table(self) -> None:
        empty = self.root / "empty.csv"
        empty.touch()
        self.assertEqual(
            Path(dispatcher.convert(str(empty))).read_text(encoding="utf-8"),
            "# empty\n\n_Empty file._\n",
        )
        source = self.root / "values.csv"
        source.write_text('field;value;unit\n"length;maximum";22;mm\nwidth;10\n', encoding="utf-8")
        self.assertEqual(
            Path(dispatcher.convert(str(source))).read_text(encoding="utf-8"),
            "# values\n\n| field | value | unit |\n| --- | --- | --- |\n"
            "| length;maximum | 22 | mm |\n| width | 10 |  |\n",
        )

    def test_empty_rows_produce_no_markdown_table(self) -> None:
        self.assertEqual(_common.format_markdown_table([]), "")

    def test_html_fallback_keeps_visible_decoded_text(self) -> None:
        source = self.root / "page.html"
        source.write_text(
            "<head><title>Hidden title</title></head><body>   "
            "</nav><nav><style>Hidden rule</style>Hidden menu</nav>"
            "<div>Visible &amp; decoded</div><script>Hidden script</script>"
            "<p>Next paragraph</p><footer>Hidden footer</footer></body>",
            encoding="utf-8",
        )
        with patch.dict(sys.modules, {"bs4": None}):
            result = dispatcher.convert(str(source))
        self.assertEqual(Path(result).read_text(encoding="utf-8"), "Visible & decoded\n\nNext paragraph\n")

    def test_legacy_office_documents_require_conversion_first(self) -> None:
        for old, new in ((".doc", ".docx"), (".ppt", ".pptx")):
            with self.subTest(extension=old):
                source = self.root / ("legacy" + old)
                source.write_bytes(b"Legacy fixture")
                with self.assertRaises(RuntimeError) as failure:
                    dispatcher.convert(str(source))
                message = str(failure.exception)
                self.assertIn(f"legacy {old} (OLE)", message)
                self.assertIn(f"convert it to {new} first", message)
                self.assertFalse(source.with_suffix(old + ".md").exists())

    def test_office_dependencies_have_prescriptive_errors_when_absent(self) -> None:
        for extension, package in (("docx", "python-docx"), ("pptx", "python-pptx")):
            with self.subTest(extension=extension):
                source = self.root / f"document.{extension}"
                source.touch()
                with patch.dict(sys.modules, {extension: None}):
                    with self.assertRaises(ImportError) as failure:
                        dispatcher.convert(str(source))
                self.assertEqual(str(failure.exception), f"{package} is required: pip install {package}")
                self.assertFalse(source.with_suffix(f".{extension}.md").exists())


class PdfPages(list):
    """A predictable subset of the PyMuPDF document interface."""

    def __init__(self, pages: list[list[tuple]], outline: list[list]) -> None:
        super().__init__(SimpleNamespace(get_text=Mock(return_value=blocks)) for blocks in pages)
        self.outline = outline

    def get_toc(self) -> list[list]:
        return self.outline


class TestPdfConversion(unittest.TestCase):
    def setUp(self) -> None:
        dispatcher.load_handlers()
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "sample.pdf"
        self.source.write_bytes(b"%PDF fixture for a backend adapter")

    def test_pymupdf_preserves_outline_anchors_lists_and_code(self) -> None:
        source = str(self.source)
        doc = PdfPages([
            [
                (0, 0, 100, 20, "Graphic fixture", 0, 1),
                (0, 0, 100, 20, "  ", 1, 0),
                (0, 0, 100, 20, "- List entry", 2, 0),
                (0, 0, 100, 20, "def work():", 3, 0),
                (0, 0, 100, 20, "An exam-\nple.\t Here.", 4, 0),
            ],
            [(0, 0, 100, 20, "Continuation", 0, 0)],
        ], [[2, " Start here ", 1], [1, "Section without a page", 0]])
        backend = SimpleNamespace(open=Mock(return_value=doc))
        explicit = self.root / "outline.md"
        with (
            patch.multiple(pdf, HAVE_PYMUPDF4LLM=False, HAVE_FITZ=True, HAVE_PYPDF=False),
            patch.object(pdf, "fitz", backend, create=True),
        ):
            rendered = Path(dispatcher.convert(source))
            self.assertEqual(rendered, self.root / "sample.md")
            self.assertEqual(dispatcher.convert(source, str(explicit), toc_only=True), str(explicit))
        self.assertEqual(
            rendered.read_text(encoding="utf-8"),
            "# sample\n\n> Document converted from PDF to Markdown for architecture and security analysis.\n\n"
            "## Document Outline\n\n - [Start here](#p1)\n- [Section without a page](#p0)\n\n---\n\n"
            "<a id='p1'></a>\n<!-- Page 1 -->\n\n## Start here\n\n"
            "- List entry\n```\ndef work():\n```\nAn example. Here.\n\n"
            "<a id='p2'></a>\n<!-- Page 2 -->\n\nContinuation\n",
        )
        self.assertEqual(
            explicit.read_text(encoding="utf-8"),
            "# Table of Contents: sample\n\n  - **Start here** (p. 1)\n"
            "- **Section without a page** (p. 0)\n",
        )
        self.assertEqual(backend.open.call_count, 2)
        backend.open.assert_called_with(source)
        doc[0].get_text.assert_called_once_with("blocks")
        doc[1].get_text.assert_called_once_with("blocks")

    def test_toc_only_uses_fitz_and_describes_missing_bookmarks(self) -> None:
        llm = SimpleNamespace(to_markdown=Mock())
        fitz = SimpleNamespace(open=Mock(return_value=PdfPages([], [])))
        with (
            patch.multiple(pdf, HAVE_PYMUPDF4LLM=True, HAVE_FITZ=True, HAVE_PYPDF=False),
            patch.object(pdf, "pymupdf4llm", llm, create=True),
            patch.object(pdf, "fitz", fitz, create=True),
        ):
            result = dispatcher.convert(str(self.source), toc_only=True)
        fitz.open.assert_called_once_with(str(self.source))
        llm.to_markdown.assert_not_called()
        self.assertEqual(
            Path(result).read_text(encoding="utf-8"),
            "# Table of Contents: sample\n\n_No internal table of contents (TOC/bookmarks) found._\n",
        )

    def test_pymupdf_without_bookmarks_still_emits_pages(self) -> None:
        backend = SimpleNamespace(open=Mock(return_value=PdfPages([[]], [])))
        with (
            patch.multiple(pdf, HAVE_PYMUPDF4LLM=False, HAVE_FITZ=True, HAVE_PYPDF=False),
            patch.object(pdf, "fitz", backend, create=True),
        ):
            result = dispatcher.convert(str(self.source))
        self.assertEqual(
            Path(result).read_text(encoding="utf-8"),
            "# sample\n\n> Document converted from PDF to Markdown for architecture and security analysis.\n\n"
            "<a id='p1'></a>\n<!-- Page 1 -->\n",
        )

    def test_structured_backend_has_priority_and_honors_destination(self) -> None:
        llm = SimpleNamespace(to_markdown=Mock(return_value=" A \tstructured\n\n\npage. "))
        fitz = SimpleNamespace(open=Mock())
        with (
            patch.multiple(pdf, HAVE_PYMUPDF4LLM=True, HAVE_FITZ=True, HAVE_PYPDF=True),
            patch.object(pdf, "pymupdf4llm", llm, create=True),
            patch.object(pdf, "fitz", fitz, create=True),
        ):
            implicit = dispatcher.convert(str(self.source))
            specified = self.root / "structured.md"
            self.assertEqual(dispatcher.convert(str(self.source), str(specified)), str(specified))
        self.assertEqual(implicit, str(self.root / "sample.md"))
        for path in (Path(implicit), specified):
            self.assertEqual(path.read_text(encoding="utf-8"), "A structured\n\npage.\n")
        self.assertEqual(llm.to_markdown.call_count, 2)
        llm.to_markdown.assert_called_with(str(self.source))
        fitz.open.assert_not_called()

    def test_pypdf_fallback_accounts_for_each_page_including_blank_pages(self) -> None:
        pages = [SimpleNamespace(extract_text=lambda: "First page text"), SimpleNamespace(extract_text=lambda: None)]
        backend = SimpleNamespace(PdfReader=Mock(return_value=SimpleNamespace(pages=pages)))
        with (
            patch.multiple(pdf, HAVE_PYMUPDF4LLM=False, HAVE_FITZ=False, HAVE_PYPDF=True),
            patch.object(pdf, "pypdf", backend, create=True),
        ):
            implicit = dispatcher.convert(str(self.source))
            specified = self.root / "plain.md"
            self.assertEqual(dispatcher.convert(str(self.source), str(specified)), str(specified))
        self.assertEqual(implicit, str(self.root / "sample.md"))
        backend.PdfReader.assert_called_with(str(self.source))
        for path in (Path(implicit), specified):
            self.assertEqual(
                path.read_text(encoding="utf-8"),
                "# sample\n\n> Document converted from PDF to Markdown via pypdf.\n\n---\n\n"
                "<a id='p1'></a>\n<!-- Page 1 -->\n\nFirst page text\n\n<a id='p2'></a>\n<!-- Page 2 -->\n",
            )

    def test_pdf_without_optional_backends_explains_install_options(self) -> None:
        with patch.multiple(pdf, HAVE_PYMUPDF4LLM=False, HAVE_FITZ=False, HAVE_PYPDF=False):
            with self.assertRaises(RuntimeError) as failure:
                dispatcher.convert(str(self.source))
        self.assertEqual(str(failure.exception), "No PDF library available: pip install pymupdf4llm, PyMuPDF, or pypdf")
        self.assertFalse(self.source.with_suffix(".md").exists())

    def test_direct_pdf_conversion_rejects_missing_input_before_loading_backends(self) -> None:
        missing = self.root / "missing.pdf"
        with self.assertRaises(FileNotFoundError) as failure:
            pdf.convert_pdf_to_markdown(str(missing))
        self.assertEqual(str(failure.exception), f"PDF not found: {missing}")

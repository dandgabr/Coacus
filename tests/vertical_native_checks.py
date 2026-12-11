"""Opt-in conversion checks that need the real document dependencies."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

import docx
import pptx
import pymupdf
import pypdf
from PIL import Image
from pptx.util import Inches

from engine import dispatcher
from verticals.architecture_si.pipelines.ingest.handlers import pdf


class TestNativeDocumentConverters(unittest.TestCase):
    def setUp(self) -> None:
        dispatcher.load_handlers()
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_docx_document_preserves_headings_lists_and_table(self) -> None:
        source = self.root / "guide.docx"
        document = docx.Document()
        document.add_heading("Overview", level=1)
        document.add_heading("Details", level=2)
        document.add_heading("Notes", level=3)
        document.add_paragraph()
        document.add_paragraph("Indented item", style="List Bullet")
        document.add_paragraph("• Literal bullet")
        document.add_paragraph("A separate paragraph.")
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Name"
        table.cell(0, 1).text = "Value"
        table.cell(1, 0).text = "Sample\nrow"
        table.cell(1, 1).text = "42"
        document.add_table(rows=0, cols=1)
        document.save(source)

        output = Path(dispatcher.convert(str(source)))
        markdown = output.read_text(encoding="utf-8")
        self.assertEqual(output, self.root / "guide.docx.md")
        self.assertEqual(
            [line for line in markdown.splitlines() if line],
            [
                "# guide", "# Overview", "## Details", "### Notes",
                "- Indented item", "- Literal bullet", "A separate paragraph.",
                "| Name | Value |", "| --- | --- |", "| Sample row | 42 |",
            ],
        )
        self.assertIn("| Name | Value |\n| --- | --- |\n| Sample row | 42 |", markdown)

    def test_pptx_separates_slides_text_and_table(self) -> None:
        source = self.root / "brief.pptx"
        presentation = pptx.Presentation()
        blank = presentation.slide_layouts[6]
        first_slide = presentation.slides.add_slide(blank)
        first_slide.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(1)).text = "Introduction"
        second_slide = presentation.slides.add_slide(blank)
        title = second_slide.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(1))
        title.text = "Results"
        title.text_frame.add_paragraph()
        body = second_slide.shapes.add_textbox(Inches(1), Inches(2), Inches(3), Inches(1))
        body.text = "A body paragraph"
        table = second_slide.shapes.add_table(2, 1, Inches(1), Inches(3), Inches(3), Inches(1)).table
        table.cell(0, 0).text = "Column"
        table.cell(1, 0).text = "Two\nlines"
        second_slide.shapes.add_table(1, 1, Inches(1), Inches(4), Inches(3), Inches(1))
        image = io.BytesIO()
        Image.new("RGB", (2, 2), "white").save(image, format="PNG")
        image.seek(0)
        second_slide.shapes.add_picture(image, Inches(1), Inches(5))
        contents = io.BytesIO()
        presentation.save(contents)
        # Create a package with a table that has no rows. The authoring API
        # requires a row, but the reader can encounter a rowless table.
        drawing = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        with ZipFile(contents) as original, ZipFile(source, "w") as modified:
            for member in original.infolist():
                data = original.read(member)
                if member.filename == "ppt/slides/slide2.xml":
                    xml = ElementTree.fromstring(data)
                    _, empty = xml.findall(f".//{drawing}tbl")
                    (row,) = empty.findall(f"{drawing}tr")
                    empty.remove(row)
                    data = ElementTree.tostring(xml, encoding="utf-8")
                modified.writestr(member, data)

        output = Path(dispatcher.convert(str(source)))
        markdown = output.read_text(encoding="utf-8")
        self.assertEqual(output, self.root / "brief.pptx.md")
        self.assertEqual(
            [line for line in markdown.splitlines() if line],
            [
                "# Presentation: brief", "---", "## Slide 1", "- Introduction", "---",
                "## Slide 2", "### Results", "- A body paragraph",
                "| Column |", "| --- |", "| Two lines |",
            ],
        )
        self.assertIn("| Column |\n| --- |\n| Two lines |", markdown)

    def test_html_uses_real_parser_for_structured_content(self) -> None:
        source = self.root / "page.html"
        source.write_text(
            "<title>Sample page</title><script>Hidden script</script>"
            "<style>Hidden style</style><nav>Hidden menu</nav>"
            "<h1>Introduction</h1><h2>Details</h2><h3>Notes</h3><h4>Small heading</h4>"
            "<p>Text &amp; markup.</p><p> </p><ul><li>First item</li></ul>"
            "<ol><li>Second item</li></ol><pre>print(1)</pre>"
            "<table><tr></tr><tr><th>Column</th></tr><tr><td>Two\nlines</td></tr></table>"
            "<table><tr></tr></table><footer>Hidden footer</footer>",
            encoding="utf-8",
        )
        output = Path(dispatcher.convert(str(source)))
        markdown = output.read_text(encoding="utf-8")
        self.assertEqual(output, self.root / "page.html.md")
        self.assertEqual(
            [line for line in markdown.splitlines() if line],
            [
                "# Sample page", "# Introduction", "## Details", "### Notes", "Text & markup.",
                "- First item", "- Second item", "```", "print(1)", "```",
                "| Column |", "| --- |", "| Two lines |",
            ],
        )
        self.assertIn("| Column |\n| --- |\n| Two lines |", markdown)
        self.assertIn("```\nprint(1)\n```", markdown)

        titleless = self.root / "titleless.htm"
        titleless.write_text("<p>Body.</p>", encoding="utf-8")
        output = Path(dispatcher.convert(str(titleless)))
        self.assertEqual(output.read_text(encoding="utf-8"), "# titleless\n\nBody.\n")

    def test_pdf_uses_the_real_backends_for_the_same_document(self) -> None:
        source = self.root / "sample.pdf"
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((72, 72), "First test paragraph.")
            document.new_page()
            document.set_toc([[1, "Introduction", 1]])
            document.save(source)

        structured = self.root / "structured.md"
        self.assertEqual(dispatcher.convert(str(source), str(structured)), str(structured))
        self.assertEqual(structured.read_text(encoding="utf-8"), "First test paragraph.\n")

        outline = self.root / "outline.md"
        self.assertEqual(dispatcher.convert(str(source), str(outline), toc_only=True), str(outline))
        self.assertEqual(
            outline.read_text(encoding="utf-8"),
            "# Table of Contents: sample\n\n- **Introduction** (p. 1)\n",
        )

        plain = self.root / "plain.md"
        # The normal installation imports pypdf only when the two preferred
        # libraries are absent. Select the real module in this isolated process.
        with (
            patch.multiple(pdf, HAVE_PYMUPDF4LLM=False, HAVE_FITZ=False, HAVE_PYPDF=True),
            patch.object(pdf, "pypdf", pypdf, create=True),
        ):
            self.assertEqual(dispatcher.convert(str(source), str(plain)), str(plain))
        self.assertEqual(
            plain.read_text(encoding="utf-8"),
            "# sample\n\n> Document converted from PDF to Markdown via pypdf.\n\n---\n\n"
            "<a id='p1'></a>\n<!-- Page 1 -->\n\nFirst test paragraph.\n\n"
            "<a id='p2'></a>\n<!-- Page 2 -->\n",
        )


if __name__ == "__main__":
    unittest.main()

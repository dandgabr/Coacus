"""Check language extraction and dependency failures on small repository fixtures."""

from __future__ import annotations

import builtins
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from engine.validators import language


class TestProseExtraction(unittest.TestCase):
    def segments(self, name: str, text: str) -> list[tuple[int, str]]:
        return language._segments(Path(name), text)

    def test_python_extracts_joined_messages_and_source_documentation(self) -> None:
        text = (
            '"""Collect messages for the dashboard."""\n'
            "def show(user):\n"
            '    """Show the active user name."""\n'
            '    print(f"Display this user {user}")\n'
            '    open_panel(help=f"Read these settings {user}")\n'
            '    identifier = f"active-{user}"\n'
            '    record(f"Retain this internal record {user}")\n'
            '    print(f"ACTIVE")\n'
        )

        self.assertEqual(self.segments("messages.py", text), [
            (1, "Collect messages for the dashboard."),
            (2, "Show the active user name."),
            (4, "Display this user "),
            (5, "Read these settings "),
        ])

    def test_invalid_python_still_reports_comments(self) -> None:
        text = "# Keep this note for review.\ndef incomplete(\n"
        segments = self.segments("incomplete.py", text)
        self.assertTrue(any(line == 1 and "Keep this note for review." in value for line, value in segments))
        self.assertEqual({line for line, _ in segments}, {1})

    def test_block_comment_boundaries_leave_source_and_annotations_unscanned(self) -> None:
        text = (
            "#pragma once\n"
            'const char *url = "https://example.com/";\n'
            "/* Explain the first alternative.\n"
            "Explain the second alternative.\n"
            "Explain the remaining alternative. */\n"
            "/* Document a separate concern here. */\n"
            "// pragma: no cover\n"
            "//     \n"
            'const char *message = "/tmp/example";\n'
        )
        self.assertEqual(self.segments("sample.h", text), [
            (3, "Explain the first alternative."),
            (4, "Explain the second alternative."),
            (5, "Explain the remaining alternative."),
            (6, "Document a separate concern here."),
        ])

    def test_shell_and_sql_comments_keep_their_format_boundaries(self) -> None:
        self.assertEqual(self.segments("sample.sh", (
            'entry="Keep the \\"quote\\" in the value. # This belongs to the value."\n'
            "fragment=word#part\n"
            "# Explain when to record the output.\n"
        )), [(3, "Explain when to record the output.")])
        self.assertEqual(self.segments("sample.sql", (
            "SELECT value FROM examples WHERE id = 1; -- Preserve this fixture filter.\n"
            "SELECT 'internal value' FROM examples;\n"
        )), [(1, "Preserve this fixture filter.")])

    def test_html_extracts_visible_and_user_facing_embedded_text(self) -> None:
        text = (
            '<img src="data.png" alt="Preview a saved draft" title>\n'
            '<input placeholder="Enter the document title">\n'
            '<script>run("Register this visible message"); run("idle");</script>\n'
            '<style>.item::before { content: "Preview this alternate state"; }</style>\n'
            '<p>  This text appears on the page.</p>\n'
            '<!-- -->\n<!-- Explain the alternate message. -->\n'
        )
        self.assertEqual(self.segments("sample.html", text), [
            (1, "Preview a saved draft"),
            (2, "Enter the document title"),
            (3, "Register this visible message"),
            (4, "Preview this alternate state"),
            (5, "This text appears on the page."),
            (7, "Explain the alternate message."),
        ])

    def test_html_parser_error_uses_document_comment_fallback(self) -> None:
        with patch.object(language._HtmlText, "feed", side_effect=ValueError("invalid character reference")):
            segments = self.segments("sample.html", "<p>Page text</p>\n  <!-- Explain the alternate message. -->\n\n")
        self.assertEqual(segments, [(2, "<!-- Explain the alternate message. -->")])

    def test_configuration_scans_comments_and_labels_per_format(self) -> None:
        cases = (
            ("settings.toml", (
                "[panel]\n\n# --- Section ---\n# Record the panel purpose.\n"
                'title = "Document the current settings"\n'
                'token = "enabled"\nopaque = "compact # note"\n'
                'hint = ""\nlink = "https://example.com/"\n'
            ), [(4, "Record the panel purpose."), (5, "Document the current settings")]),
            ("defaults.gitignore", "# Record generated outputs.\n\n /examples/*.txt\n", [
                (1, "Record generated outputs."),
            ]),
            ("settings.yml", (
                "title: >\n  Record the current settings\n\n  before opening the panel.\n"
                "id: opaque\nidentifier: clean # comment\nname: Example document\n"
                "run: ${{ inputs.example }}\n"
            ), [
                (1, "Record the current settings before opening the panel."),
                (7, "Example document"),
            ]),
        )
        for name, text, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(self.segments(name, text), expected)

    def test_frontmatter_description_and_body_retain_locators(self) -> None:
        self.assertEqual(self.segments(
            "SKILL.md", "---\nname: preview\ndescription: Display and inspect a draft.\n---\n"
            "Review the displayed content.\n# Next Steps\nSelect the next action.\n",
        ), [
            (3, "Display and inspect a draft."),
            (5, "Review the displayed content."),
            (6, "# Next Steps Select the next action."),
        ])
        self.assertEqual(self.segments("SKILL.md", "---\nname: preview\n---\nDisplay the next step.\n"), [
            (4, "Display the next step."),
        ])
        self.assertIn((1, "--- Review the incomplete document."), self.segments(
            "SKILL.md", "---\nReview the incomplete document.\n",
        ))
        self.assertEqual(
            self.segments("example.md", "Read the introduction.\n\nRead the separate example.\n"),
            [(1, "Read the introduction."), (3, "Read the separate example.")],
        )

    def test_indented_delimiter_stays_in_frontmatter_and_preserves_body_location(self) -> None:
        text = (
            "---\nname: preview\ndescription: |\n  Display the preview.\n"
            "  ---\n  Explain the selected item.\n---\nReview the visible result.\n"
        )
        self.assertEqual(self.segments("SKILL.md", text), [
            (3, "Display the preview. --- Explain the selected item."),
            (8, "Review the visible result."),
        ])

    def test_markdown_source_and_terminal_examples_keep_prose_locations(self) -> None:
        fence = "\x60" * 3
        text = "\n".join((
            f"{fence}text",
            "The output shows a summary.",
            "Résumé",
            "file.txt",
            fence,
            "",
            fence,
            "Here is the full result.",
            "[internal values are omitted here]",
            fence,
            "",
            f"{fence}js",
            "// Show the current selection.",
            "// file.txt",
            'emit("Read the full example carefully")',
            'emit("id")',
            fence,
        ))
        self.assertEqual(self.segments("guide.md", text), [
            (2, "The output shows a summary. Résumé"),
            (8, "Here is the full result."),
            (13, "Show the current selection. Read the full example carefully"),
        ])

    def test_json_scans_review_reasons_and_routing_terms(self) -> None:
        self.assertEqual(self.segments(language.EXCEPTIONS, (
            '{\n  "exceptions": [null, {"path": "examples/fixture",\n'
            '                   "reason": "Keep the approved routing term."}]\n}\n'
        )), [(3, "Keep the approved routing term.")])
        self.assertEqual(self.segments("knowledge/routing/lexicon.json", (
            '{\n "description": "Choose the active route.",\n "agents": {\n'
            '  "editor": ["first term", 7, "second term"], "fallback": "ignore this value"\n }\n}\n'
        )), [(2, "Choose the active route."), (4, "first term"), (4, "second term")])
        self.assertEqual(self.segments("knowledge/routing/lexicon.json", '{"description":7,"agents":[]}\n'), [])
        terms = self.segments("knowledge/routing/lexicon.json", '["Unassigned routing term"]\n')
        self.assertFalse(any(value for _, value in terms))

    def test_json_locates_escaped_and_repeated_prose(self) -> None:
        self.assertEqual(self.segments("configuration.json", (
            '{\n "summary": ["First summary", 7, "Example r\\u00e9sum\\u00e9"],\n'
            ' "details": "Example r\\u00e9sum\\u00e9",\n'
            ' "identifier": "Ignore this value."\n}\n'
        )), [(2, "First summary"), (2, "Example résumé"), (3, "Example résumé")])
        self.assertEqual(self.segments("configuration.json", "{\n  Invalid input needs review.\n\n"), [
            (1, "{"), (2, "Invalid input needs review."),
        ])
        self.assertEqual(self.segments("LICENSE", "First license line.\nSecond license line.\n"), [
            (1, "First license line. Second license line."),
        ])


class TestLanguageGateFailures(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = self.root / language.EXCEPTIONS
        self.manifest.parent.mkdir()

    def test_installed_dependencies_are_required_at_module_import(self) -> None:
        file = Path(language.__file__)
        spec = importlib.util.spec_from_file_location("isolated_language_gate", file)
        module = importlib.util.module_from_spec(spec)
        import_module = builtins.__import__

        def import_without_optional_packages(name, *args, **kwargs):
            if name in {"lingua", "wordfreq"}:
                raise ImportError(name)
            return import_module(name, *args, **kwargs)

        with patch.object(builtins, "__import__", side_effect=import_without_optional_packages):
            spec.loader.exec_module(module)
        findings = module.validate(self.root)
        self.assertEqual(len(findings), 1)
        self.assertIn("required for the repository language gate", findings[0])
        self.assertIn("lingua-language-detector", findings[0])
        self.assertIn("wordfreq", findings[0])

    def test_model_initialization_errors_are_blocking(self) -> None:
        with patch.object(language.LanguageDetectorBuilder, "from_all_languages", side_effect=RuntimeError("model unavailable")):
            findings = language.validate(self.root)
        self.assertEqual(findings, [
            "lingua-language-detector failed to initialize; needs human review: model unavailable",
        ])

    def test_fallback_inventory_excludes_git_metadata_when_git_is_unavailable(self) -> None:
        notes = self.root / "notes.txt"
        notes.touch()
        private = self.root / ".git" / "metadata.txt"
        private.parent.mkdir()
        private.touch()
        failure = FileNotFoundError("The Git executable is unavailable.")
        with patch.object(language.subprocess, "check_output", side_effect=failure):
            self.assertEqual(language._inventory(self.root), [notes])

    def test_inventory_covers_tracked_and_untracked_artifacts_but_excludes_ignored_files(self) -> None:
        def git(*args: str) -> None:
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, timeout=10)

        git("init", "-q")
        (self.root / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
        for name in ("tracked.txt", "untracked.txt", "ignored.txt", "removed.txt"):
            (self.root / name).touch()
        git("add", "tracked.txt", "removed.txt")
        (self.root / "removed.txt").unlink()
        self.assertEqual(
            [path.name for path in language._inventory(self.root)],
            [".gitignore", "tracked.txt", "untracked.txt"],
        )

    def test_manifest_rejects_invalid_documents_before_scanning_files(self) -> None:
        for payload in (b"{", b'{"exceptions": 1}', b"{}", b"\xff"):
            with self.subTest(payload=payload):
                self.manifest.write_bytes(payload)
                findings = language.validate(self.root)
                self.assertEqual(len(findings), 1)
                self.assertIn("invalid exception manifest", findings[0])

    def test_manifest_rejects_bad_entries_and_missing_targets(self) -> None:
        entry = {
            "path": "notes.txt", "scope": "file", "sha256": "0" * 64,
            "reason": "Keep the approved source text.",
        }
        self.manifest.write_text(json.dumps({"exceptions": [
            "notes.txt",
            {**entry, "scope": "global"},
            {**entry, "path": "../notes.txt"},
            entry,
        ]}), encoding="utf-8")
        self.assertEqual(language.validate(self.root), [
            f"{language.EXCEPTIONS}: exception 0 must contain only path, scope, sha256, reason",
            f"{language.EXCEPTIONS}: exception 1 requires a relative path, segment/file scope, SHA-256, and justified reason",
            f"{language.EXCEPTIONS}: exception 2 requires a relative path, segment/file scope, SHA-256, and justified reason",
            f"{language.EXCEPTIONS}: exception path does not exist: notes.txt",
        ])

    def test_unreadable_inventory_member_blocks_validation(self) -> None:
        missing = self.root / "missing.txt"
        with patch.object(language, "_inventory", return_value=[missing]):
            findings = language.validate(self.root)
        self.assertEqual(len(findings), 1)
        self.assertIn("missing.txt: unreadable text artifact; needs human review", findings[0])

    def test_validation_checks_canonical_text_without_repeating_generated_copies(self) -> None:
        prose = "Especialistas compartilham conhecimento livremente."
        generated = (
            ".agents/example.txt", "docs/reference/python-api.md",
            "examples/dist/example.txt", "harnesses/example/bootstrap/example.txt",
        )
        for name in (*generated, "canonical.txt"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(prose, encoding="utf-8")
        findings = language.validate(self.root)
        self.assertEqual(len(findings), 1)
        self.assertIn("canonical.txt:1:", findings[0])


class TestLanguageConfidence(unittest.TestCase):
    sample = "Inspect the status of the current document."

    def finding(self, detector, lexical):
        with patch.object(language, "_word_frequency_evidence", return_value=lexical):
            return language._classify_segment("notes.txt", 2, self.sample, detector, {})

    def test_prediction_error_and_empty_confidence_are_actionable(self) -> None:
        class BrokenDetector:
            def compute_language_confidence_values(self, _sample):
                raise ValueError("invalid model result")

        self.assertEqual(self.finding(BrokenDetector(), None),
                         "notes.txt:2: detection failed; needs human review (invalid model result)")
        detector = SimpleNamespace(compute_language_confidence_values=lambda _: [])
        self.assertIn("language not confidently classified", self.finding(detector, None))

    def test_sentence_confidence_is_used_when_lexical_evidence_is_unavailable(self) -> None:
        english = language.Language.ENGLISH
        french = language.Language.FRENCH
        cases = (
            ([(english, 0.90)], None),
            ([(english, 0.10)], "language confidence 0.100, margin 0.100"),
            ([(french, 0.60), (english, 0.59)], "language confidence 0.600, margin 0.010"),
            ([(french, 0.80), (english, 0.05)], "non-English language FRENCH"),
        )
        for candidates, expected in cases:
            with self.subTest(candidates=candidates):
                values = [SimpleNamespace(language=lang, value=score) for lang, score in candidates]
                detector = SimpleNamespace(compute_language_confidence_values=lambda _: values)
                result = self.finding(detector, None)
                if expected is None:
                    self.assertIsNone(result)
                else:
                    self.assertIn(expected, result)

    def test_equation_only_samples_do_not_reach_sentence_language_model(self) -> None:
        class UnexpectedDetector:
            def compute_language_confidence_values(self, _sample):
                raise AssertionError("equations do not require a language prediction")

        for equation in ("123 + 4", r"x = \int y", "meshSize=baseValue+ offsetScale*tileHeight/2"):
            with self.subTest(equation=equation):
                self.assertIsNone(language._classify_segment("notes.txt", 2, equation, UnexpectedDetector(), {}))

    def test_sentence_units_ignore_blank_input_and_preserve_known_abbreviations(self) -> None:
        self.assertEqual(language._sentence_units("  "), [])
        self.assertEqual(language._sentence_units("1. Dr. Smith checked, e.g. the archive. Continue."), [
            "1. Dr. Smith checked, e.g. the archive.", "Continue.",
        ])

    def test_lexical_evidence_requires_comparable_languages_and_words(self) -> None:
        evidence = language._word_frequency_evidence
        evidence.cache_clear()
        self.addCleanup(evidence.cache_clear)
        with patch.object(language, "zipf_frequency") as lookup:
            self.assertIsNone(evidence("123 + 4"))
            with patch.object(language, "_WORD_FREQUENCY_LANGUAGES", ("en",)):
                self.assertIsNone(evidence("Review this brief example."))
            lookup.assert_not_called()

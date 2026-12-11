"""Bounded, reproducible properties for canonical metadata and handoffs."""

from __future__ import annotations

import random
import string
import unittest

from engine import frontmatter, toon


SEED = 20261211
EXAMPLES = 200


class TestInputProperties(unittest.TestCase):
    def test_toon_accepts_reordered_fields_and_rejects_duplicates(self) -> None:
        rng = random.Random(SEED)
        values = {"@FROM": "sender", "@TO": "receiver", "@STATUS": "OK", "@CTX": "case"}
        for index in range(EXAMPLES):
            summary = "".join(rng.choices(string.ascii_letters + "áé", k=rng.randint(1, 32)))
            fields = {**values, "@SUMMARY": summary, "@ACTION_NEEDED": "review"}
            rows = [f"{key}: {value}" for key, value in fields.items()]
            rng.shuffle(rows)
            newline = rng.choice(("\n", "\r\n"))
            payload = newline.join(rows) + newline
            duplicate = rng.choice(list(fields))
            with self.subTest(seed=SEED, example=index, payload=payload, duplicate=duplicate):
                self.assertEqual(toon.parse(payload), fields)
                self.assertEqual(toon.validate(payload), [])
                repeated = payload + f"{duplicate}: {fields[duplicate]}{newline}"
                self.assertEqual(toon.validate(repeated), [f"duplicate field {duplicate}"])

    def test_frontmatter_preserves_metadata_across_ordering_and_line_endings(self) -> None:
        rng = random.Random(SEED)
        for index in range(EXAMPLES):
            name = "".join(rng.choices(string.ascii_lowercase, k=rng.randint(1, 12)))
            description = f"Example entry for {name}"
            tags = [f"{name}, selected", "plain"]
            name_scalar = rng.choice((name, f"'{name}'", f'"{name}"'))
            description_scalar = rng.choice((description, f"'{description}'", f'"{description}"'))
            entries = [
                f"name: {name_scalar}", f"description: {description_scalar}",
                f'tags: ["{tags[0]}", plain]',
            ]
            rng.shuffle(entries)
            newline = rng.choice(("\n", "\r\n"))
            payload = newline.join(("---", *entries, "---", "# Example", ""))
            with self.subTest(seed=SEED, example=index, payload=payload):
                expected = {"name": name, "description": description, "tags": tags}
                document = frontmatter.parse(payload)
                self.assertEqual(document.meta, expected)
                self.assertEqual(document.body, "# Example\n")
                malformed = newline.join(("---", *entries, "# Example", ""))
                with self.assertRaisesRegex(frontmatter.FrontmatterError, "missing closing"):
                    frontmatter.parse(malformed)

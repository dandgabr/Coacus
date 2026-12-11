"""Optional coverage-guided pilot for synthetic frontmatter documents."""

from __future__ import annotations

import sys

import atheris

with atheris.instrument_imports(include=["engine.frontmatter"]):
    from engine import frontmatter


def check_frontmatter(data: bytes) -> None:
    provider = atheris.FuzzedDataProvider(data)
    newline = provider.PickValueInList(["\n", "\r\n"])
    name_quote = provider.PickValueInList(["", "'", '"'])
    description_quote = provider.PickValueInList(["", "'", '"'])
    reordered = provider.ConsumeBool()
    missing_delimiter = provider.ConsumeBool()
    suffix = provider.ConsumeBytes(24).hex() or "zero"
    name = f"sample-{suffix}"
    description = f"Example document {suffix}"
    tags = [f"{name}, selected", "plain"]
    fields = [
        f"name: {name_quote}{name}{name_quote}",
        f"description: {description_quote}{description}{description_quote}",
        f'tags: ["{tags[0]}", plain]',
    ]
    if reordered:
        fields.reverse()
    body = "# Synthetic example"
    closing = () if missing_delimiter else ("---",)
    text = newline.join(("---", *fields, *closing, body, ""))
    if missing_delimiter:
        try:
            frontmatter.parse(text)
        except frontmatter.FrontmatterError:
            return
        raise AssertionError("frontmatter accepted a missing closing delimiter")

    parsed = frontmatter.parse(text)
    assert parsed.meta == {"name": name, "description": description, "tags": tags}
    assert parsed.body == body + "\n"


if __name__ == "__main__":
    atheris.Setup(sys.argv, check_frontmatter)
    atheris.Fuzz()

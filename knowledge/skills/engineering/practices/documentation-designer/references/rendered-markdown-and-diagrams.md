# Rendered Markdown and Diagram Verification

## Build the coverage inventory

Resolve the Markdown parser, enabled extensions, diagram renderer and pinned
versions from the project. Use the matching official documentation and actual
pipeline configuration to enumerate supported features. Identify which features
come from the Markdown dialect, a hosting platform or the site's own pipeline.
Record unavailable types and extensions with their reason. Give every supported
type a focused example in the showcase when claiming complete coverage.

## Verify the served output

Build and serve the relevant revision. Inspect the article and generated HTML or
SVG in every supported appearance, including a narrow reading viewport.
Verify that code, tables, callouts, figures, captions and diagrams are legible
on their effective backgrounds. Check that each figure and caption share
their intended alignment and visual grouping.

For connected SVG diagrams, check that line ends meet their intended markers
in the correct direction and that the line does not cross the visible tip.
Check collisions that obscure text, connectors or meaningful geometry.
Check label size, wrapping and spacing, including dense diagrams and journey
layouts. A successful parse or an SVG element alone does not prove usable output.
For a shared fix, exercise each affected family rather than assuming they use
the same renderer or styling hooks.

Record the revision, renderer inventory, route, appearance and viewport.
Exercise the checks against controlled defects such as a detached marker,
an illegible label and a diagram using a default palette so the results
distinguish those failures from successful rendering.

# Decision Records

Committed Architecture Decision Records (MADR 3.0), one per decision that binds
the repository. The convention is normative in
[`docs/standards/decision-records.md`](../standards/decision-records.md).

Harness examples in these records describe the capabilities at the time of
each decision. See the [lifecycle matrix](../reference/lifecycle-matrix.md)
for current adapters and the [cleanup guide](../install.md#removing-older-cursor-and-command-code-installations)
for retired adapters.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-guardrail-model-action-vs-event.md) | Guardrails are policies over actions (PAER), not events | accepted |
| [0002](0002-decision-semantics-and-degradation.md) | Decision semantics and per-harness degradation | accepted |
| [0003](0003-enforce-vs-present-verification.md) | Enforce-vs-present verification | accepted |
| [0004](0004-hook-composition-and-ordering.md) | Hook composition and ordering | accepted |
| [0005](0005-part-b-boundary-and-one-way-interface.md) | Self-improvement boundary and one-way interface | accepted |
| [0006](0006-default-policy-posture.md) | Default guardrail policy posture | accepted |
| [0007](0007-cross-platform-os-independence.md) | Cross-Platform OS Independence and Python-Exclusive Scripting | accepted |
| [0008](0008-canonical-ui-styles-expansion-and-showcase.md) | Canonical UI Styles Expansion (82 Pure Styles), Decoupling and Showcase Integration | accepted |
| [0009](0009-absorb-external-agent-patterns-as-native-content.md) | Absorb external agent patterns as Coacus-native content | accepted |
| [0010](0010-ask-channel-gating.md) | Ask channel gating | accepted |
| [0011](0011-command-deny-evaluation-contract.md) | Command deny evaluation contract | accepted |
| [0012](0012-event-binding-and-enforced-events.md) | Event binding and enforced events | accepted |
| [0013](0013-skill-gap-candidate-type.md) | Skill-gap candidate type | accepted |
| [0014](0014-mcp-action-verb.md) | MCP action verb | accepted |
| [0015](0015-guard-self-protection.md) | Guard self-protection | accepted |
| [0016](0016-prompt-submit-hook.md) | Prompt-submit hook on Claude Code | accepted |
| [0017](0017-protected-surfaces-rung.md) | Reject proposals that touch the loop's protected surfaces | accepted |
| [0018](0018-tool-post-note-hook.md) | Note policies on tool output (`tool.post`) | accepted |
| [0019](0019-isolated-hook-python.md) | Run every hook script with `python -I` | accepted |
| [0020](0020-turn-stop-and-codex-prompt-hooks.md) | A stop rule for `turn.stop`, and the prompt hook on Codex | accepted |

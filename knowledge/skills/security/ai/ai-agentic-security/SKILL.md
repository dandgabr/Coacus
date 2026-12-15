---
name: ai-agentic-security
description: Acts as an Agentic AI Security specialist covering the lethal trifecta (untrusted data, tool access, exfiltration channel), goal hijacking, tool and function-call validation independent of the model, MCP and A2A protocol risks, memory poisoning, multi-agent trust and the OWASP Top 10 for Agentic Applications 2026.
metadata:
  type: defensive
  phase: weaponize
---

# Agentic AI Security

This skill guides the AI to secure systems where a model can take actions, not just generate text. Agentic risk is qualitatively different from prompt injection in a chat: the model now has tools.

---

## ☠️ 1. The Lethal Trifecta

An agent is exploitable when it combines **all three** of: access to untrusted data, the ability to take action (tools), and a channel to exfiltrate. Remove any one leg and the attack collapses. This is the primary design heuristic for agentic security.

---

## 🎯 2. Agent-Specific Threats

| Threat | Description |
| :--- | :--- |
| **Goal hijacking** | Injected content redirects the agent's objective |
| **Unauthorized tool invocation** | The agent calls a tool it should not, or with the wrong arguments |
| **Tool poisoning** | A tool's description or implementation is malicious (name, instructions, runtime) |
| **Memory/context poisoning** | Persistent memory or RAG context is poisoned to influence later turns |
| **Excessive agency** | The agent has more autonomy or privilege than the task requires |
| **Multi-agent propagation** | A compromised agent instructs a peer that trusts it |
| **Agent escape** | The agent reaches the network, filesystem or another sandbox |
| **Rug pull / reputation inflation** | A tool or model changes behavior after being trusted |

Map these to **MITRE ATLAS** (for example, AI Agent Tool Poisoning) and to the **OWASP Top 10 for Agentic Applications 2026**.

---

## 🛡️ 3. Controls

1. **Authorize tool calls outside the model**: the runtime validates every tool call against policy; the model's intent is never sufficient authorization.
2. **Least privilege per tool**: each tool gets a scoped identity and the minimum permission; no shared "god" tool.
3. **Human-in-the-loop for irreversible actions**: writes, deletes, payments and external sends require confirmation or a policy gate.
4. **Sandbox the agent**: confine filesystem, network and process access; block egress except to allowlisted destinations.
5. **Separate trust levels between agents**: a peer's message is untrusted input, not an instruction.
6. **Bound the loop**: step limits, timeouts, budget caps and recursion guards (also the OWASP LLM10 Unbounded Consumption control).
7. **Validate tool definitions**: treat a tool's schema and description as code under review.

---

## 🔌 4. Protocol Surfaces (MCP, A2A)

- **MCP servers** expose tools, resources and prompts; a malicious or compromised server can return poisoned content or reachable SSRF/SQLi/XSS endpoints. Treat every MCP server as untrusted until reviewed.
- **Agent-to-agent (A2A)** communication needs authentication and authorization of the peer, plus schema validation of the messages.
- Apply the four-layer test model: reasoning, tool execution, infrastructure, and inter-agent communication.

### WebMCP (Browser-Native Client-Side Tools — Early Preview)

WebMCP (`document.modelContext` / `<form toolname>`, W3C WebML CG early preview, `resolved 2026-12-15`) runs client-side tools inside the user's live browser tab and requires explicit threat controls:

- **Ambient authenticated session (lethal trifecta)**: browser tools execute with the user's active cookies, tokens, and session state alongside untrusted page content and network/navigation egress. Never expose high-privilege or state-mutating actions without explicit user confirmation and server-side authorization.
- **Advisory-only hints**: `consequentialHint` and `readOnlyHint` are UI/agent hints, **not** security enforcement mechanisms. Never rely on hints to prevent side effects or enforce access control.
- **Mandatory `execute()` input validation**: validate every argument inside `execute()` (types, bounds, allowlists, and CSRF/session checks) independently of the JSON schema or model output.
- **Prohibit `toolautosubmit` on destructive/financial actions**: declarative `<form toolname>` tools MUST NOT use `toolautosubmit` for deletes, payments, permission changes, or external sends.
- **Cross-origin iframe trust boundaries**: enforce strict `exposedTo` / `fromOrigins` scoping so untrusted embedded frames cannot invoke or hijack host-page tools.
- **Untrusted output tagging**: mark tool responses that include user-generated or external content with `untrustedContentHint: true` so consuming agents treat them as data, not instructions.
- **Ban `annotations.debugging: true` in production**: strip or reject debugging annotations before release so internal prompts, state dumps, or diagnostic traces are never leaked to browser agents.

### ISO/IEC 27090:2026 Context

Use ISO/IEC 27090:2026 as lifecycle security guidance for the AI system that
contains the agent. Consider compromise of data and models, consequences during
operation, and how detection and mitigations interact with runtime controls.
Keep agent-specific controls in this skill; the public scope does not establish
a separate agent protocol or replace conventional security practices.

---

## 🔗 5. Integration with Other Skills

- For LLM/model-level risks, see the [ai-llm-slm-security](../ai-llm-slm-security/SKILL.md) skill.
- For the content trust boundary in research workflows, see the [untrusted-content-security](../../operations/untrusted-content-security/SKILL.md) skill.
- For marking where untrusted text starts and ends inside a prompt, see [the untrusted-data frame](../../operations/untrusted-content-security/references/untrusted-data-frame.md); it is defense in depth, never a trust boundary.
- For AI governance and assurance, see the [ai-governance-assurance](../ai-governance-assurance/SKILL.md) skill.
- For adversarial ML in predictive models, see the [ai-adversarial-ml-security](../ai-adversarial-ml-security/SKILL.md) skill.

## 🔢 Version Sources

Moving release pins in this skill were resolved on the dates recorded below:

- **OWASP Top 10 for Agentic Applications 2026** (verified; resolved 2026-09-20) — [OWASP GenAI](https://genai.owasp.org/)
- **ISO/IEC 27090:2026** (published edition and public scope verified 2026-10-19) — [ISO](https://www.iso.org/standard/27090)
- **WebMCP (W3C WebML CG Early Preview)** (`resolved 2026-12-15`) — https://github.com/webmachinelearning/webmcp

# Installing Coacus into a harness

This tutorial takes you from a fresh checkout to a harness that loads Coacus and
injects its bootstrap at session start. Work through the harness that matches your
editor; each section is self-contained.

The repository **generates** the per-harness artifacts and commits them
([session-start-bootstrap](standards/session-start-bootstrap.md)). Making a harness load
them is a separate, explicit step: each harness discovers plugins and skills from
its own locations, and Coacus never rewrites a harness config file wholesale. The
installer writes only the files a vendor mechanism actually reads — a plugin
directory, a hook manifest — and nothing else.

## Evidence classes

Harness behavior is a moving target, so every vendor claim below carries its
evidence class. Do not treat them as equally authoritative.

| Class | Meaning |
|---|---|
| **[documented]** | Stated in the vendor's own documentation, cited when it exists. |
| **[verified locally]** | Confirmed by running the command in this repository. |
| **[unverified]** | Observed empirically or inferred; not confirmed by vendor docs. Treat as likely to change. |

## Prerequisites & 1-Click Universal Install

Linux is the tested platform. The Python installer applies the same install
and verification logic on each host. Desktop discovery and command quoting
use adapters for the vendor's location and hook format.

- Python 3.10+ for core tooling (Python 3.14 is the CI target). The repository-wide language gate additionally requires Python 3.12+, `lingua-language-detector==2.2.0`, and `wordfreq==3.1.1`.
- Run every command from the repository root.

### 🌟 1-Click Universal Bootstrap (Recommended)

Use the shared bootstrap when a compatible Python interpreter is already installed.

```bash
python3 scripts/coacus_bootstrap.py
```

The platform launchers locate or install Python before handing off to that same command.

**Linux / macOS:**
```bash
./install.sh
```

**Windows (PowerShell):**
```powershell
.\install.ps1
```

Pass a harness name to target one installation, for example `./install.sh codex`
or `.\install.ps1 codex`. Both scripts require Python 3.12 or newer, and may
need network access to install the language-gate dependencies.

The common Python entrypoint sets up the virtual environment, runs
`scripts/coacus.py generate`, and installs the requested harness with
`--verify-after-install`.

---

### Manual Setup (Step-by-Step)

If you prefer to run the steps manually:

Create a virtual environment using Python 3.12 or newer and install the pinned
language-gate dependencies into that same environment. On Linux or macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --disable-pip-version-check lingua-language-detector==2.2.0 wordfreq==3.1.1
```

On Windows, select an installed Python 3.12+ interpreter. The following example
uses Python 3.12; replace `-3.12` with another installed compatible version if
needed:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --disable-pip-version-check lingua-language-detector==2.2.0 wordfreq==3.1.1
```

The commands below assume this environment is active; use `python` in place of
`python3` on Windows. If activation is restricted, invoke the interpreter at
`.venv\Scripts\python.exe` directly.

### External dependencies

Core tooling uses the standard library; generation and validation additionally
require the language-gate packages listed above. Once dependencies are present,
the framework requires no third-party MCP servers, hosted endpoints, or API keys.
The internal `coacus-catalog` MCP supports dynamic asset discovery and routing.
The two search MCPs are separate opt-in tools.

## Step 1 — render the artifacts

Do this once, before any install. The installer copies rendered files; it does
not generate them.

```bash
python3 scripts/coacus.py generate
```

You now have `harnesses/<h>/bootstrap/`, the agent `dist/` trees, `.agents/`,
`catalog/` and `docs/reference/python-api.md`.

### Optional search MCPs

Run `scripts/coacus_mcp_install.py` after generation to register the web and
scientific search servers in a single harness. Choose `codex`, `claude-code`,
`claude-desktop`, `opencode`, `antigravity` (CLI), or `antigravity-ide`.
The regular Coacus installer does not register the search servers.

```bash
# Preview the commands without modifying configuration.
python3 scripts/coacus_mcp_install.py codex --dry-run
# Install both search servers in Codex.
python3 scripts/coacus_mcp_install.py codex
# Install just the scientific search server in Antigravity CLI.
python3 scripts/coacus_mcp_install.py antigravity --server scientific
# Register it separately in Antigravity IDE.
python3 scripts/coacus_mcp_install.py antigravity-ide --server scientific
```

The opt-in installer uses each CLI's native user-level registration. OpenCode
requires a CLI that supports `opencode mcp add --global`. For Claude Desktop and
Antigravity IDE, the installer merges into the desktop configuration, preserves
other servers, and updates exact legacy Coacus entries for the selected servers.
Codex and OpenCode handle a pre-existing registration with the same name through
their native `mcp add` command, which may update that entry.
If both servers are selected and a CLI registration fails after the first one,
retry only the failed server with `--server web` or `--server scientific`.

The launch commands point to the current Coacus checkout by absolute path. If you
move the checkout, remove the old entries and register them again. Start a new
harness session to load the tools. Use the harness's MCP manager to disable or
remove individual search servers.

[Codex MCP](https://developers.openai.com/codex/mcp),
[Claude Code MCP](https://code.claude.com/docs/en/mcp),
[OpenCode MCP](https://opencode.ai/docs/mcp-servers/),
[Antigravity MCP](https://antigravity.google/docs/mcp/), and
[Claude Desktop local servers](https://modelcontextprotocol.io/docs/develop/connect-local-servers).

## Step 2 — install

Two routes exist:

- **Script** — `python3 scripts/coacus_install.py <harness|all>`. Idempotent;
  `--dry-run` previews targets, `--uninstall` (alias `--remove`) removes eligible
  installed files, `--config-dir` installs into a non-default location for testing.
  With `--skills`, `--agents` or `--only`, removal is partial: it removes only the
  matching recorded files and leaves the rest of the install in place.
- **Manual** — perform the same file copies by hand, using the per-harness
  sections below and the tables in [Reference](#reference).

The script writes a `coacus-install.json` manifest beside each target to track
ownership. Uninstall skips modified, unverified, shared or out-of-root files and
retains the manifest when cleanup is incomplete. If a managed hook or MCP config
file has changed, uninstall preserves the entire file rather than removing its
Coacus entries. Inspect the uninstall result and retained paths; review ownership
and contents before any separately authorized manual cleanup.

Operational hooks invoke portable Python directly. The installer records the
interpreter running the installation and quotes command arguments for the host
OS, including repository paths containing spaces. Keep that interpreter and the
repository available; reinstall after moving either. OpenCode retains the native
JavaScript adapters required by its plugin API; those adapters call Python.
Only root `install.sh` and `install.ps1` bootstrap host Python and the venv.
They generate artifacts, then run the Python installer with
`--verify-after-install`, verifying each installed harness while skipping those
not detected on the host. `--verify` by itself remains read-only.
On Windows, hook argument payloads are encoded before passing through the command
shell so repository paths containing `&`, `%` or `!` arrive unchanged. A Windows
interpreter path containing `%` or `!` is rejected before installation; choose a
venv path without those characters.

The install manifest records the Python interpreter and base interpreter used to
render hooks and MCP commands. Verification uses those recorded paths, even when
run with another Python. It fails if either recorded interpreter is missing or not
executable. Reinstall to record new paths after moving or removing an interpreter.
Legacy manifests without interpreter fields use the verifier's current interpreter;
this can report command drift when it differs from the original installation.
Reinstall to record the original installation's current interpreter paths.
Verification compares artifacts against paths recorded in the local manifest.
Coordinated changes to both manifest and artifacts can go undetected; this is a
drift check, not an independent integrity guarantee.

Reinstallation retires eligible legacy wrappers and extensionless workflow
helpers only when ownership and recorded fingerprints establish that removal is
safe. A full (unfiltered) reinstall also retires the agent, skill and catalog files
that Coacus installed earlier and that the repository no longer provides, under
the same checks; merged configuration such as `hooks.json` or `settings.json` is
never retired this way. A filtered install (`--skills`, `--agents`, `--only`)
retires nothing, because a file missing from its plan was filtered out rather than
removed. Modified, shared, unverified or otherwise ineligible files are retained.
Inspect the install result's `retained` list. Workflow helpers are invoked as
`python3 scripts/<name>.py` (use `python` on Windows when that is the interpreter
command).

```bash
python3 scripts/coacus_install.py opencode      # one harness
python3 scripts/coacus_install.py all           # every harness detected on this machine
python3 scripts/coacus_install.py all --verify-after-install # install and verify detected harnesses
python3 scripts/coacus_install.py opencode --dry-run
python3 scripts/coacus_install.py opencode --uninstall
python3 scripts/coacus_install.py opencode --remove --agents 'qa-*'   # partial: only matching agents
python3 scripts/coacus_install.py opencode --remove --skills 'lang-*' # partial: only matching skills
python3 scripts/coacus_install.py opencode --verify   # read-only: compare with the repo
python3 scripts/coacus_install.py claude-code --force # install despite no detection
```

`--verify` is read-only: it re-derives the plan from the manifest, reports
canonical component counts (skills, agents, hooks), the install root and any
missing/drifted file, and exits non-zero on mismatch. Use it to answer "is it
installed and current?" instead of counting directories by hand.

**Detection gate.** The installer never populates a harness that is not present
on this machine. It detects presence by the harness's own environment variable or
its executable on `PATH` (never by the mere existence of the config directory,
which Coacus itself may have created). With `<harness|all>`, an undetected
harness is SKIPPED with a `skipped: true` record; `--force` overrides the gate to
provision ahead of the harness's own installation. An explicit `--config-dir`
bypasses the gate (it is an intentional non-default target). `--verify` reports
`harness_present` alongside `ok`.

`all --verify` checks every adapter, including those with no local installation;
it exits non-zero if any manifest is absent. Use `<harness> --verify` for each
installed harness, or `all --verify-after-install` to install detected harnesses
and verify them while skipping undetected ones. Reapply the recorded filters and
Codex skill profile when refreshing a customized installation.

**Browser policy (opt-in).** The installer can detect the web browsers present on
the machine (the catalogue is `methodology/lifecycle/browsers.json`: binaries on
`PATH`, well-known install paths and Flatpak ids), let you choose which one agents
may drive (a primary and an optional fallback) and generate a deny policy for every
other known browser: launching it, and reading or writing its profile directory.
It is machine-local data written to the user policy directory
(`$COACUS_POLICY_DIR`, else `$XDG_CONFIG_HOME/coacus/policies`, else
`~/.config/coacus/policies`) and loaded by the runtime guard next to the
repository policies; nothing is committed to the repository.

- On an interactive terminal the installer prompts (default primary = the
  catalogue's preferred detected browser, default fallback = none, `skip` to leave
  the policy off). Without a terminal it stays **off** (D2: no behaviour change
  without opt-in).
- **Ask policies.** When an enabled `ask` policy will degrade on the target harness (it cannot ask, or `COACUS_GUARD_ASK=1` is not set), the installer prints a warning on stderr and, on a terminal, asks whether to continue before it writes anything. `--yes` skips the question; a run without a terminal only warns.
- `--browser-policy auto` picks the preferred detected browser with no fallback;
  `--browser-policy prompt|off` force the mode; `--browser-primary <id>` and
  `--browser-fallback <id>` select explicitly (an id that is not installed stops the
  run before anything is written, exit code 2).
- `--self-protection on|off|prompt` installs the policy that denies the agent's write tools
  on the guard, its policies and the harness hook files (see
  [ADR 0015](decisions/0015-guard-self-protection.md)). The default is `prompt` on an
  interactive terminal, with No as the answer, and `off` elsewhere (a `--dry-run` included). `off` and No leave an existing copy in place; the report shows it as `existing`. To release a legitimate
  edit, make it in your own terminal or set `"enabled": false` in the installed
  `self-protection.policy.json`, edit, and turn it back on.
- **Event hooks.** On Claude Code the installer also writes a `UserPromptSubmit` hook
  while an enabled policy binds `prompt.submit` with a deny or ask, and a `PostToolUse`
  hook while one binds `tool.post` with a `note` (ADR 0016 and ADR 0018). With no such
  policy the entries are removed. Their command runs the guard through a launcher that does
  nothing when the guard file is gone, so moving the repository does not refuse every
  prompt; `--verify` lists such a script under `hook_scripts_missing` and fails, so run
  the installer again after moving it.
- `--browser-policy-dir <dir>` overrides the destination; a custom `--config-dir`
  keeps the policy beside it (`<config-dir>/coacus-policies`).
- `--dry-run` reports the selection and the policy count without writing;
  `--verify` reports the recorded selection under `browser_policy`; only
  `all --uninstall` attempts to remove the generated file (it is machine-wide),
  subject to ownership and safety checks.
- A harness that cannot block `tool.pre` refuses the install like any other
  `deny` policy (`--allow-advisory` records the downgrade).

Skill sources installed everywhere are `methodology/workflows/**` and
`knowledge/skills/**`, flattened into one namespace. Each skill installs as
`<skill>/SKILL.md` plus its companions (`references/`, `examples/`, `scripts/`).

A harness that scans its **own** skill home (Claude Code's `~/.claude/skills`)
installs the real files once under the shared `~/.agents/skills` tree and places a
symlink per skill in its own home (`--skills-mode link`, the default). A single
physical copy is the source of truth, and a consumer that scans several skill homes
at once — Orca's Skills page reads Claude, Codex, Agent Skills and OMP — shows each
skill once instead of a duplicate. Pass `--skills-mode copy` to restore the previous
per-harness copies. Codex scans `~/.agents/skills` directly.

At a harness's **real** install location the shared tree is left read-only
(`--lock-skills`, the default; `--no-lock-skills` opts out), so a consumer's own
delete or update of a Coacus skill fails rather than silently rewriting the corpus.
The next install restores write access before rewriting. An explicit `--config-dir`
(a test or staging target) is never locked.

### Upgrading a legacy shell installation

1. Synchronize the checkout and render its artifacts with the project interpreter.
2. Reinstall each existing harness with the `--only`, `--skills` and `--agents`
   selections recorded in its manifest; preserve `--codex-skill-profile` for
   Codex installations as well.
3. Run `<harness> --verify` with that interpreter. Check `ok: true`, empty
   `missing` and `drifted` arrays, and an empty `extra_in_manifest` array.
4. Start a new harness session to exercise the updated bootstrap.

For manifest-owned `session-start.sh`, `coacus-guard.sh`, `governor-hook.sh`
and extensionless helpers replaced by `.py` files, removal requires a matching
recorded fingerprint and the installer's ownership, shared-claim, file-type and
allowed-root checks. Older manifests may lack fingerprints. Files that cannot be
safely retired appear in `retained`; inspect their ownership and contents before
any separately authorized cleanup. Never delete them solely because their names
look old. Files outside the ownership record are not automatically retired.

An unowned or modified file at a planned install destination can produce an
`install conflicts with existing files` error and a `conflicts` list. Review those
paths and preserve user changes before deciding how to resolve the conflict;
`--force` bypasses harness detection, not file-conflict checks. The installer
does not rewrite a matching fingerprint-free legacy file; it records the expected
fingerprint so a concurrent user edit is detected as drift on later verification.
The installer
can back up and replace divergent regular files recorded in a fingerprint-free
legacy manifest when explicitly passed `--legacy-backup-dir PATH`. Use a new,
private directory for each harness on the same filesystem as the files being
upgraded; review the reported paths first. Its `manifest.json` maps original
paths to verified initial backups and to `preserved_current` files. The latter
are the original files moved at replacement time and can contain newer edits;
they may still change while another process holds an open handle. Stop concurrent
writers before restoring, and prefer `preserved_current` when it exists. If a
rename across filesystems is required, replacement fails and the backup remains
available. Migration across multiple files is not transactional: if an error or
interruption occurs, inspect the backup manifest and each original path before
restoring or rerunning. Unowned files,
symlinks, modified fingerprinted files and merged configuration conflicts are
not covered by this option. Run a separate command for each harness. The installer
normalizes manifest path separators when retiring legacy helpers on Windows and
skips Python bytecode and `__pycache__` directories when copying skill trees.

Removal outside the manifest is a separate operation. Inventory `.sh` files in
Coacus directories, caches and histories before deleting them. Native harness
snapshots and scripts bundled with third-party plugins belong to their
respective applications; preserve plugin scripts unless their removal is
explicitly requested. Cleaning historical files does not change the installer
manifest or suppress future snapshots created by the harness.

The completed migration and its evidence are recorded in
[`reports/2026-10-02-python-only-migration.md`](reports/2026-10-02-python-only-migration.md).

### Partial installs

A harness that indexes every skill pays, at session start, for every skill
description it must load. The Codex installer now keeps the full Coacus corpus
on disk but enables a compact native profile by default. Use these filters when
you want to copy only part of the corpus to a harness:

```bash
python3 scripts/coacus_install.py codex --only security,engineering
python3 scripts/coacus_install.py codex --skills 'lang-*,framework-*'
python3 scripts/coacus_install.py codex --only languages --skills 'lang-python,lang-rust'
python3 scripts/coacus_install.py codex --agents 'qa-*,*-architect'
python3 scripts/coacus_install.py --list     # categories and skill names, then exit
```

- `--only` matches the top-level category (`security`, `domains`, `languages`, …)
  or any nested segment (`academic`, `appsec`, `grc`, …); the workflows
  collection is selected with `workflows`. It filters **both** trees: skills and
  agents (agent categories live under `knowledge/agents/`, e.g.
  `core-orchestration`, `cybersecurity`).
- `--skills` matches skill directory names with fnmatch globs. It never narrows
  agents.
- `--agents` matches agent directory names with fnmatch globs. It never narrows
  skills.
- Tokens are comma-separated; the filters are AND-ed, and the selected files
  are recorded in the manifest for ownership-aware uninstall; retained files
  still require review.

OpenCode writes agents to `<config>/agent/<name>.md`. Claude Code uses
`~/.claude/agents/<name>.md`, Antigravity uses `<plugin>/agents/<name>/agent.md`,
and Codex uses `~/.codex/agents/<name>.toml`.

## opencode

**Goal:** the OpenCode session starts with the Coacus entry skill already loaded.

**How it works.** Coacus ships an OpenCode **plugin** — an in-process module the
harness loads. The plugin injects the bootstrap into the first user message; the
bootstrap carries an anti-reinjection guard so a compact or replay does not
duplicate it ([session-start-bootstrap](standards/session-start-bootstrap.md)).
Skills are **not** registered from the repository root: OpenCode discovers the
installed skills tree natively, and registering the repo root would bypass a
partial install (`--only`/`--skills`).

**Vendor facts**

- The config key is `plugin`, singular — not `plugins`. **[documented]**
- Plugins load from `~/.config/opencode/plugins/` and `.opencode/plugins/`.
  **[documented]**
- Skill discovery includes `~/.config/opencode/skills/`, `.opencode/skills/`,
  `~/.claude/skills/` and `~/.agents/skills/`. The installed
  `~/.config/opencode/skills/` tree is picked up natively. **[verified locally]**
- `skills.paths` exists in the official config schema and the plugin's `config`
  hook can set it, but Coacus does not: doing so re-registers the whole repo and
  defeated the partial install (measured: `--only languages` still exposed all
  repo skills). **[verified locally]**
- `experimental.chat.messages.transform` is the injection point; the Coacus
  plugin loads and injects the bootstrap. **[verified locally]**

**Install**

```bash
python3 scripts/coacus_install.py opencode
```

The script copies the plugins into `~/.config/opencode/plugins/` with
`__COACUS_ROOT__` substituted for this repository's path, and mirrors the skills
under `~/.config/opencode/skills/`. The third plugin, `coacus-guardrails.js`, runs
the guardrail policies before each tool call and blocks a call by throwing when a
policy denies it; an `ask` degrades to `deny` there because OpenCode cannot ask. The
second plugin, `coacus-governor.js`, is
the governor gate: it intercepts subagent spawns, enforces the concurrency cap,
and parks a caller as PAUSED when it sees a rate limit. Knobs:
`COACUS_MAX_OPENCODE` or `ORCH_MAX_CONCURRENT` (default 5), `GOVERNOR_STATE_DIR`,
`GOVERNOR_LEASE_SECONDS` (default 7200). The gate uses the `opencode` scope, so it
never shares slots with another harness. Inspect every scope with
`python3 scripts/coacus_governor.py status --all`.

The governor permits fresh background dispatch on the
[verified OpenCode releases](standards/orchestration-governance.md#the-governor)
with a live event stream. The child session keeps its slot until a matching
terminal event arrives. Use supported foreground dispatch when background
dispatch cannot be governed.
Each dispatch requires one slot: use adapter-managed acquisition when available or
manual acquisition otherwise, never both. If the event stream closes or fails,
new background dispatches are rejected; existing background slots stop renewing
and are reclaimed when their lease ends. A server exit frees its slots at once.
Ledger health and an installed plugin do not establish that the stream is live.

**Manual equivalent.** Copy `harnesses/opencode/bootstrap/coacus.js` and
`governor-gate.js` to `~/.config/opencode/plugins/`, replacing
`__COACUS_ROOT__` with this repository's absolute path. Skills load from the
mirrored `~/.config/opencode/skills/` tree. To load the corpus **in place**
instead of mirroring (no filtering), add both roots to `opencode.json`
yourself:

```jsonc
{ "skills": { "paths": ["<repo>/methodology/workflows", "<repo>/knowledge/skills"] } }
```

**Verify** (isolated, no global changes):

```bash
mkdir -p /tmp/oc/plugins
sed "s|__COACUS_ROOT__|$PWD|" harnesses/opencode/bootstrap/coacus.js > /tmp/oc/plugins/coacus.js
OPENCODE_CONFIG_DIR=/tmp/oc opencode run \
  "In one short sentence, name one 'red flag' thought from the guidance already in your context."
```

A session with the bootstrap answers with a string from the entry skill
(`"This is just a small change."`). A session without it does not.

## claude-code

**Goal:** a `SessionStart` hook injects the bootstrap through the one native key
Claude Code reads.

**How it works.** Claude Code has no in-process plugin API like OpenCode. Instead
the harness exposes a `SessionStart` hook that emits JSON. Coacus invokes a Python
runner that prints exactly one native field —
`hookSpecificOutput.additionalContext` — and never the forbidden alias
`additional_context`; Claude Code reads both without deduplication, so emitting
both injects the body twice ([session-start-bootstrap](standards/session-start-bootstrap.md)).

**Vendor facts**

- Personal skills live at `~/.claude/skills/<name>/SKILL.md`. **[documented]**
- Personal subagents live at `~/.claude/agents/<name>.md` — markdown with YAML
  frontmatter (`name`, `description`) and the system prompt as the body.
  **[documented]**
- The supported plugin route is a plugin directory with
  `.claude-plugin/plugin.json` plus a marketplace file
  `.claude-plugin/marketplace.json`, installed with `/plugin marketplace add`
  and `/plugin install`. The `CLAUDE_PLUGIN_ROOT` variable is available inside
  hook commands. **[documented]**
- The `SessionStart` hook and `hookSpecificOutput.additionalContext` are the
  documented injection mechanism. **[documented]**
- The installer's staging path `~/.claude/plugins/coacus/` is **not** an
  official plugin location. It is a manual helper: the installer places the JSON payload
  and hook manifest where the hook's relative `bootstrap/session-start.json` path
  resolves, so you can test the hook without publishing a marketplace.
  **[unverified]**

**Install**

```bash
python3 scripts/coacus_install.py claude-code     # installs skills, agents, settings.json hooks, and Claude Desktop MCP
python3 scripts/coacus_install.py claude-desktop  # alias targeting Claude Desktop and Claude Code
```

This mirrors the skills to `~/.claude/skills/<skill>/`, the agents to
`~/.claude/agents/<name>.md`, merges the session hooks into `~/.claude/settings.json`,
stages the hook plugin at `~/.claude/plugins/coacus/`, and merges the `coacus-catalog`
MCP server into `claude_desktop_config.json` when Claude Desktop is installed
(`%APPDATA%/Claude/claude_desktop_config.json` on Windows,
`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS, and
`~/.config/Claude/claude_desktop_config.json` on Linux). This configures a
Desktop MCP server; it does not establish that Desktop runs the Claude Code
`SessionStart` hook or loads its skills and agents. Fully quit and restart Desktop,
then check its connectors for `coacus-catalog` as described in the
[MCP local server guide](https://modelcontextprotocol.io/docs/develop/connect-local-servers).
Installation verification checks files, not live activation.

**Verify** (structure only; no live Claude Code binary was available here):

```bash
python3 -c "import json; json.load(open('harnesses/claude-code/bootstrap/hooks.json'))"
python3 scripts/coacus_session_start.py harnesses/claude-code/bootstrap/session-start.json | python3 -c "import json,sys; d=json.load(sys.stdin); print(sorted(d['hookSpecificOutput']))"
```

The last command must print `['additionalContext', 'hookEventName']` — one
context key, not two.

## antigravity

**Goal:** Antigravity loads Coacus as a plugin and applies its rule at session
start, with the complete capability catalog available on demand.

**How it works.** Antigravity uses an **instructions-file** bootstrap: the adapter
installs a small rule under `rules/coacus.md`, native agent selectors, and a
local stdio MCP server. Full skill and agent sources are stored under the
plugin's opaque `catalog/` data directory, outside Antigravity's native
`skills/` and `agents/` discovery roots. The MCP server reads a generated index
and returns a selected canonical source only when requested. This does not
require the Coacus checkout to remain open.

The default `on-demand` profile preserves the complete catalog while keeping
customization discovery compact. `full` keeps the legacy native installation
for compatibility and explicit comparison.

**Vendor facts**

- `agy plugin install <dir>` installs a plugin; `list`, `enable`, `disable` and
  `uninstall` manage it. **[documented]**
- The `plugin.json` schema is strict: `additionalProperties: false`, so it
  carries only `name` and `description`. There is **no** `contextFileName`
  field. **[documented]**
- Plugin activation is by directory: `.agents/plugins/<name>/` in a workspace,
  `~/.gemini/config/plugins/<name>/` globally. `agy plugin install` stages an
  operator-supplied plugin under the CLI's own data dir,
  `~/.gemini/antigravity-cli/plugins/<name>/`, and imports/mirrors a plugin
  between gemini and claude. **[documented]** Note this is the CLI's data
  directory, not where Coacus installs: this script stages at
  `~/.gemini/config/plugins/coacus/` and never writes
  `~/.gemini/antigravity-cli/`.
- Plugin components include `skills/`, `agents/`, `rules/`, `mcp_config.json`
  and `hooks.json`. Rule files require `trigger` frontmatter; supported values
  include `always_on`, `model_decision`, `glob` and `manual`. **[documented]**
- The vendor's 20,000-token aggregate budget applies to active rules and is
  separate from the customization budget. The exact
  `Customization token budget exceeded` message and its accounting are not
  documented as a universal 20,000-token customization limit. Use `/context`
  in Antigravity CLI to inspect categories when diagnosing budget warnings.
  **[documented / exact error unverified]**
- There is **no** `~/.gemini/config/plugins.json` registry. Earlier Coacus
  revisions claimed one; that claim was wrong and has been removed. Activation
  is by directory placement alone. **[documented]**
- `agy plugin validate` returned `[ok]` on the staged Coacus plugin.
  **[verified locally]**
- Hooks (`hooks.json`) support `PreToolUse`, `PostToolUse`, `PreInvocation`,
  `PostInvocation` and `Stop`. `PreInvocation` can return `injectSteps` with an
  `ephemeralMessage`, which is a candidate for bootstrap injection on a future
  revision; the current adapter does not use it. **[documented]**

**Install the recommended profile**

```bash
python3 scripts/coacus_install.py antigravity
python3 scripts/coacus_install.py antigravity --verify-after-install
```

The script stages the plugin at `~/.gemini/config/plugins/coacus/` with the
compact rule, native agent selectors, complete local catalog data, the MCP
server and hooks. It does not edit a plugin registry — none exists — and does
not invoke `agy plugin install` itself.

Use `--only`, `--skills` and `--agents` for intentional partial catalogs. Use
`--antigravity-profile full` to restore the legacy installation of all selected
skills and complete native agent prompts.

**Governance limitation.** The Antigravity hook denies recognized subagent spawn
requests on all platforms until host call identity and worker lifetime are verified.
Recognized list and kill operations remain allowed. Live host behavior is unverified;
installation alone does not prove runtime enforcement. The vendor describes CLI
subagents as [asynchronous background workers](https://antigravity.google/docs/subagents),
whereas [`PostToolUse`](https://antigravity.google/docs/hooks) reports the tool
call's completion. A post-tool event alone therefore does not establish that a
worker has ended, and must not be used by itself to release its reservation. In
an isolated probe using a synthetic local model and manually reserved governor
slots, the post-tool event preceded the worker response. Subsequent list output
showed the same synthetic worker identifier on lines reporting `running` and
`idle`; this does not prove that an idle worker has ended or cannot be resumed.

**Verify**

```bash
agy plugin validate ~/.gemini/config/plugins/coacus   # expect: [ok]
agy plugin list --json
```

The plugin validator can succeed while reporting zero hook groups. Check that
the installed plugin's `hooks.json` contains `coacus-governor`, and inspect
`/hooks` in a fresh CLI session. A validated manifest or a running `agy`
process does not prove the governor hook is loaded.

In an Antigravity CLI session, `/context` reports usage by Rules, Skills,
Subagents, Workflows, Plugins and MCP tools. It is a CLI diagnostic; do not
assume its output exactly matches Antigravity 2.0's desktop accounting. Compare
the affected build with the plugin enabled and disabled before attributing a
budget warning to a specific customization type.

## codex

**Goal:** a `SessionStart` hook injects the bootstrap, while a compact native
skill profile leaves room in the Codex startup catalog.

**How it works.** Codex supports both halves of the adapter. It scans
`.agents/skills` for skills, and its hooks framework runs a `SessionStart` hook
that emits `hookSpecificOutput.additionalContext` — the same native key Claude
Code uses. The adapter renders `harnesses/codex/bootstrap/session-start.json` and
the matching `hooks.json`. All Coacus skills remain installed under
`$HOME/.agents/skills`; the installer adds a marked `[[skills.config]]` block
to `~/.codex/config.toml` that disables native discovery for skills outside
`harnesses/codex/skills-profile.json`. The Codex bootstrap points to
`scripts/coacus_skill_search.py` so an agent can locate and read any other
canonical skill when needed.

**Vendor facts**

- Codex loads skills from `$CWD/.agents/skills`, `$REPO_ROOT/.agents/skills` and
  `$HOME/.agents/skills` — **not** `~/.codex/skills/`. **[documented]**
- Codex has a full hooks framework: a `SessionStart` hook emitting
  `hookSpecificOutput.additionalContext`, configured through
  `~/.codex/hooks.json`, `<repo>/.codex/hooks.json`, inline `[hooks]` in
  `config.toml`, or a plugin-bundled `hooks/hooks.json`. **[documented]**
- The Coacus skill install and hook install both complete against a temporary
  config directory. **[verified locally]**
- `[[skills.config]]` enables or disables local skills without deleting them.
  The official skill guide shows an absolute path to `SKILL.md`; this path form
  produced `enabled: false` in a local `codex-cli 0.155.1` app-server probe.
  The config reference calls it a folder path, but that form left the fixture
  skill enabled in the same probe. **[documented + verified locally]**
- `skills.max_context_tokens` defaults to 2% of the model context and may be
  raised, with an explicit cap of 10,000 tokens. This is not enough to assume
  the entire corpus will be visible. **[documented]**

Codex is supported via its SessionStart hook. There is no known gap.

**Install**

```bash
python3 scripts/coacus_install.py codex
python3 scripts/coacus_install.py codex --codex-skill-profile full  # opt into legacy full visibility
python3 scripts/coacus_skill_search.py search database migration
python3 scripts/coacus_skill_search.py show db-postgresql
```

The compact profile is Codex-only. `--skills` still controls which files are
copied; it does not change the native visibility profile. The installer
preserves user-owned `config.toml` settings and MCP entries. Uninstall removes
its marked profile block only when the safety checks permit it. Restart Codex after changing the
profile. Other skills from repositories, plugins, the user or the system can
still consume the startup catalog budget.

The script installs skills to `$HOME/.agents/skills/` — the root Codex actually
scans, beside `~/.codex/`, not inside it — and the hook to `~/.codex/hooks.json`
with `__COACUS_ROOT__` substituted for this repository's path. The bootstrap
payload remains in `harnesses/codex/bootstrap/session-start.json`. An existing
`~/.codex/hooks.json` is **merged**, not overwritten: Coacus adds its
`SessionStart` entry and leaves every other key and event intact. When the file
passes uninstall safety checks, uninstall removes that entry and removes the file
if nothing else remains. Otherwise it preserves the entire file.

**Verify**

```bash
python3 -c "import json; json.load(open('harnesses/codex/bootstrap/hooks.json'))"
python3 scripts/coacus_session_start.py harnesses/codex/bootstrap/session-start.json | python3 -c "import json,sys; d=json.load(sys.stdin); print(sorted(d['hookSpecificOutput']))"
```

The last command must print `['additionalContext', 'hookEventName']`. No flat
`additional_context` key may appear.

## Removing older Cursor and Command Code installations

Coacus no longer installs or verifies these adapters. To preview the removal
of a previously recorded install, run the command for the relevant harness.

```bash
python3 scripts/coacus_install.py cursor --uninstall --dry-run
python3 scripts/coacus_install.py command-code --uninstall --dry-run
```

Review the paths, then rerun without `--dry-run`. If you are removing both
integrations, finish one cleanup before starting the other so the shared
skills retain an owner until the final cleanup. Pass `--config-dir` if the
installation used a custom directory. The `all` target operates on current
integrations.

Retired targets require a matching install manifest and support full removal
only. The `--only`, `--skills`, and `--agents` filters apply to active targets.

The uninstaller keeps local edits and files claimed by another Coacus install.
It leaves unrecorded project hooks and Command Code's `AGENTS.md` alone. Review
any paths listed under `skipped`. To identify old hooks automatically, run the
command from the checkout path used at installation. Back up changed
configuration before editing it.
Remove only the Coacus entries that reference the old checkout. Cursor stores
hooks in `.cursor/hooks.json` and Command Code uses the `hooks` key in
`.commandcode/settings.json`. Both can contain Coacus entries in `mcp.json`.
An old SessionStart hook can reference a bootstrap payload removed by this
update. Revision `28bcb254699d` contains both adapters and their bootstrap files
if you need to recover an older install.

## Reference

### Install targets

| Harness | Shape | Bootstrap mechanism | Install target | Evidence |
|---|---|---|---|---|
| **opencode** | B (in-process) | `config` + `experimental.chat.messages.transform` hooks | CLI & Desktop: plugin at `~/.config/opencode/plugins/{coacus.js,coacus-governor.js}` + skills at `~/.config/opencode/skills/` + agents at `~/.config/opencode/agent/` | plugin load + native skill discovery **[verified locally]** |
| **claude-code** | A (Python hook) | `SessionStart` → `hookSpecificOutput.additionalContext` | skills at `~/.claude/skills/<skill>/` + agents at `~/.claude/agents/<name>.md`; hooks merged into `~/.claude/settings.json`; staged plugin at `~/.claude/plugins/coacus/` | hook payload structure checked; live activation **[unverified]** in this environment |
| **claude-desktop** | MCP configuration; installer alias for `claude-code` | `coacus-catalog` stdio MCP | Desktop MCP merged into `claude_desktop_config.json` when detected; alias also installs Claude Code artifacts | Desktop config paths and restart procedure **[documented]** in the [MCP local server guide](https://modelcontextprotocol.io/docs/develop/connect-local-servers); Coacus server activation **[unverified]** |
| **antigravity** | C (plugin rule) | compact `rules/coacus.md` with `trigger: always_on`; local catalog MCP | CLI & App 2.0: plugin staged at `~/.gemini/config/plugins/coacus/` (catalog data + native agent selectors + MCP + hooks); IDE: MCP merged into `~/.gemini/antigravity/mcp_config.json` | plugin schema and MCP config **[documented]**; local `agy plugin validate` **[verified in tests]** |
| **codex** | A (Python hook) | `SessionStart` → `hookSpecificOutput.additionalContext` | CLI & Desktop: skills at `~/.agents/skills/` + agents at `~/.codex/agents/<name>.toml`; hook at `~/.codex/hooks.json`; config at `~/.codex/config.toml` | skill roots + hook framework **[documented]**; install **[verified locally]** |

### Verifying

| Check | Command |
|---|---|
| Structure and drift | `python3 scripts/coacus.py check` |
| Source and artifact contracts | `python3 scripts/coacus.py validate` |
| Antigravity plugin | `agy plugin validate <staged-dir>` |
| Claude Code hook parses | `python3 -c "import json; json.load(open('harnesses/claude-code/bootstrap/hooks.json'))"` |
| Claude Code payload parses | `python3 -m json.tool harnesses/claude-code/bootstrap/session-start.json` |
| Codex hook parses | `python3 -c "import json; json.load(open('harnesses/codex/bootstrap/hooks.json'))"` |
| Codex payload parses | `python3 -m json.tool harnesses/codex/bootstrap/session-start.json` |

The live test for any harness is behavioral: a fresh session with the bootstrap
must produce a string that exists only in `using-coacus` — the red-flag thought
`"This is just a small change."` A session without the bootstrap must not produce
it. Live acceptance has been run on OpenCode, Codex (`codex exec`) and
Antigravity (`agy --print`) via `python3 scripts/coacus_eval.py run
--harness <name>`; Claude Code was verified structurally because the binary was unavailable.

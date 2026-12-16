#!/usr/bin/env python3
"""Register the optional local Coacus search MCPs with a harness."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.desktop_paths import desktop_layout  # noqa: E402
from engine.governor.locking import exclusive_lock  # noqa: E402

SEARCH_MCPS = {"web": "coacus-web-search", "scientific": "coacus-scientific-search"}
CLI_COMMANDS = {
    "codex": ("codex", "mcp", "add", "{name}", "--"),
    "claude-code": ("claude", "mcp", "add", "--scope", "user", "{name}", "--"),
    "opencode": ("opencode", "mcp", "add", "{name}", "--global", "--"),
    "antigravity": ("agy", "mcp", "add", "{name}", "--"),
}


def read_config(path: Path) -> dict:
    """Read a JSON object, treating only a missing file as empty."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON in {path}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def search_servers(root: Path, selected: tuple[str, ...]) -> dict[str, list[str]]:
    """Resolve the selected stdio launch commands from the rendered manifests."""
    root = root.resolve()
    executable = getattr(sys, "_base_executable", None) or sys.executable
    servers: dict[str, list[str]] = {}
    for key in selected:
        name = SEARCH_MCPS[key]
        manifest = root / "knowledge" / "mcps" / name / "dist" / "mcp.json"
        data = read_config(manifest)
        args = data.get("args")
        if (
            data.get("name") != name
            or data.get("transport") != "stdio"
            or data.get("command") != "python3"
            or not isinstance(args, list)
            or not args
            or any(not isinstance(arg, str) or not arg for arg in args)
        ):
            raise ValueError(f"Invalid or missing search MCP manifest: {manifest}. Run coacus.py generate.")
        script = (root / args[0]).resolve()
        if not script.is_relative_to(root / "scripts") or not script.is_file():
            raise ValueError(f"Search MCP script must exist inside {root / 'scripts'}: {script}")
        servers[name] = [executable, str(script), *args[1:]]
    return servers


def registration_command(harness: str, name: str, launch: list[str]) -> list[str]:
    """Build a native CLI registration command without a shell."""
    return [*(part.format(name=name) for part in CLI_COMMANDS[harness]), *launch]


def pending_servers(
    path: Path, servers: dict[str, list[str]], *, migrate_legacy: bool = False
) -> tuple[dict, dict[str, list[str]]]:
    """Skip identical registrations and protect conflicting names in JSON configs."""
    config = read_config(path)
    existing = config.get("mcpServers", {})
    if not isinstance(existing, dict):
        raise ValueError(f"Expected an mcpServers object in {path}")
    pending: dict[str, list[str]] = {}
    for name, launch in servers.items():
        if name not in existing:
            pending[name] = launch
            continue
        entry = existing[name]
        if migrate_legacy and len(launch) >= 2 and entry == {
            "transport": "stdio",
            "enabled": True,
            "command": "python3",
            "args": [f"scripts/{Path(launch[1]).name}", *launch[2:]],
        }:
            pending[name] = launch
            continue
        if not isinstance(entry, dict) or (entry.get("command"), entry.get("args")) != (
            launch[0], launch[1:]
        ):
            raise ValueError(f"A different configuration for {name} already exists in {path}")
    return config, pending


def register_desktop(path: Path, servers: dict[str, list[str]]) -> None:
    """Merge registrations into a desktop MCP configuration atomically."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with exclusive_lock(path.with_name(".coacus-search-mcps.lock")):
        config, pending = pending_servers(path, servers, migrate_legacy=True)
        if not pending:
            return
        entries = dict(config.get("mcpServers", {}))
        entries.update({
            name: {"command": launch[0], "args": launch[1:]} for name, launch in pending.items()
        })
        updated = dict(config, mcpServers=entries)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
                temp_path = Path(output.name)
                output.write(json.dumps(updated, indent=2, ensure_ascii=False) + "\n")
            if path.exists():
                temp_path.chmod(stat.S_IMODE(path.stat().st_mode))
            if read_config(path) != config:
                raise ValueError(f"Configuration changed while registering search MCPs: {path}. Retry the command.")
            temp_path.replace(path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)


def desktop_config_path(home: Path) -> Path:
    """Prefer an existing desktop config or the detected package's config directory."""
    layout = desktop_layout(home)
    candidates = layout.claude_configs()
    existing = next((path for path in candidates if path.is_file()), None)
    if existing is not None:
        return existing
    return next((path for path in candidates if path.parent.is_dir()), layout.claude_config)


def main(argv: list[str] | None = None) -> int:
    """Register selected search MCPs or preview the registration without writing."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("harness", choices=(*CLI_COMMANDS, "claude-desktop", "antigravity-ide"))
    parser.add_argument("--server", choices=tuple(SEARCH_MCPS), action="append", help="Select a server (default: both).")
    parser.add_argument("--dry-run", action="store_true", help="Show the planned registrations without writing.")
    args = parser.parse_args(argv)
    try:
        servers = search_servers(ROOT, tuple(args.server or SEARCH_MCPS))
        if args.harness in {"claude-desktop", "antigravity-ide"}:
            home = Path.home()
            path = (
                desktop_config_path(home) if args.harness == "claude-desktop"
                else home / ".gemini" / "antigravity" / "mcp_config.json"
            )
            if args.dry_run:
                print(json.dumps({"config": str(path), "servers": servers}, indent=2))
            else:
                register_desktop(path, servers)
                print(f"Configured {', '.join(servers)} in {path}")
            return 0

        if args.dry_run:
            print(json.dumps([registration_command(args.harness, name, launch) for name, launch in servers.items()], indent=2))
            return 0
        cli = CLI_COMMANDS[args.harness][0]
        if not shutil.which(cli):
            raise ValueError(f"The {cli} CLI must be on PATH to register these servers")
        config_path = None
        if args.harness == "claude-code":
            claude_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()).expanduser()
            config_path = claude_dir / ".claude.json"
        elif args.harness == "antigravity":
            config_path = Path.home() / ".gemini" / "config" / "mcp_config.json"
        if config_path is not None:
            _, pending = pending_servers(config_path, servers)
            for name in servers:
                if name not in pending:
                    print(f"{name} is already configured in {args.harness}")
            servers = pending
        for name, launch in servers.items():
            result = subprocess.run(registration_command(args.harness, name, launch), check=False, timeout=60)
            if result.returncode:
                print(f"Registration failed for {name} in {args.harness}", file=sys.stderr)
                return result.returncode
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"Search MCP installation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

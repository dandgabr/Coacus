"""Resolve desktop application locations for installer discovery."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DesktopLayout:
    """Application paths, optional package locations, and configuration paths."""

    applications: Mapping[str, tuple[Path, ...]]
    packages: Mapping[str, tuple[Path, str]]
    claude_config: Path
    claude_package_config: Path | None = None

    def _packages_for(self, harness: str) -> list[Path]:
        search = self.packages.get(harness)
        if search is None:
            return []
        directory, pattern = search
        try:
            return sorted(directory.glob(pattern)) if directory.is_dir() else []
        except OSError:
            return []

    def contains(self, harness: str) -> bool:
        """Check whether an executable, installation marker or package exists."""
        if harness == "claude-desktop":
            harness = "claude-code"
        for path in self.applications.get(harness, ()):
            try:
                if path.exists():
                    return True
            except OSError:
                continue
        return bool(self._packages_for(harness))

    def claude_configs(self) -> list[Path]:
        """Return the canonical configuration followed by packaged alternatives."""
        paths = [self.claude_config]
        if self.claude_package_config is not None:
            paths.extend(package / self.claude_package_config for package in self._packages_for("claude-code"))
        return paths


def desktop_layout(home: Path) -> DesktopLayout:
    """Resolve vendor installation conventions at the host boundary."""
    antigravity = (home / ".gemini/antigravity", home / ".gemini/antigravity-cli")
    codex = (home / ".codex/app-server-control", home / ".codex/app-server-daemon")
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData/Local"))
        roaming = Path(os.environ.get("APPDATA") or (home / "AppData/Roaming"))
        programs = Path(os.environ.get("ProgramFiles") or "C:/Program Files")
        programs_x86 = Path(os.environ.get("ProgramFiles(x86)") or "C:/Program Files (x86)")
        config = roaming / "Claude/claude_desktop_config.json"
        return DesktopLayout(
            applications={
                "antigravity": (
                    local / "Programs/Antigravity/Antigravity.exe",
                    local / "Programs/antigravity-ide/Antigravity.exe",
                    programs / "Antigravity/Antigravity.exe",
                    programs_x86 / "Antigravity/Antigravity.exe",
                    roaming / "npm/agy.cmd", roaming / "npm/antigravity.cmd", *antigravity,
                ),
                "claude-code": (
                    local / "AnthropicClaude/claude.exe",
                    local / "Programs/Claude/Claude.exe",
                    local / "Programs/claude-code/claude.exe",
                    config, config.parent, roaming / "npm/claude.cmd",
                ),
                "codex": (
                    local / "Programs/Codex/Codex.exe",
                    local / "Programs/openai-codex/codex.exe",
                    programs / "Codex/Codex.exe", programs_x86 / "Codex/Codex.exe",
                    roaming / "npm/codex.cmd", *codex,
                ),
                "opencode": (
                    local / "Programs/OpenCode/OpenCode.exe",
                    local / "Programs/opencode/opencode.exe",
                    programs / "OpenCode/OpenCode.exe", programs_x86 / "OpenCode/OpenCode.exe",
                    roaming / "npm/opencode.cmd", roaming / "opencode",
                ),
            },
            packages={
                "claude-code": (local / "Packages", "Claude_*"),
                "codex": (local / "Packages", "OpenAI.Codex*"),
            },
            claude_config=config,
            claude_package_config=Path("LocalCache/Roaming/Claude/claude_desktop_config.json"),
        )

    if sys.platform == "darwin":
        config_root = home / "Library/Application Support"
        config = config_root / "Claude/claude_desktop_config.json"
        app_folders = (Path("/Applications"), home / "Applications")
        return DesktopLayout(
            applications={
                "antigravity": (
                    *(folder / bundle for folder in app_folders for bundle in ("Antigravity.app", "Antigravity IDE.app")),
                    *antigravity,
                ),
                "claude-code": (*(folder / "Claude.app" for folder in app_folders), config, config.parent),
                "codex": (*(folder / "Codex.app" for folder in app_folders), *codex),
                "opencode": (*(folder / "OpenCode.app" for folder in app_folders), config_root / "opencode"),
            },
            packages={},
            claude_config=config,
        )

    config = home / ".config/Claude/claude_desktop_config.json"
    flatpak = Path("/var/lib/flatpak/app")
    local_flatpak = home / ".local/share/flatpak/app"
    return DesktopLayout(
        applications={
            "antigravity": (Path("/opt/Antigravity/antigravity"), Path("/usr/share/antigravity/antigravity"), *antigravity),
            "claude-code": (
                Path("/opt/Claude/claude"), config, config.parent,
                flatpak / "com.anthropic.Claude", local_flatpak / "com.anthropic.Claude",
            ),
            "codex": (Path("/opt/Codex/codex"), Path("/usr/share/codex/codex"), *codex),
            "opencode": (
                Path("/opt/OpenCode/opencode"), Path("/usr/share/opencode/opencode"),
                flatpak / "ai.opencode.OpenCode", local_flatpak / "ai.opencode.OpenCode",
            ),
        },
        packages={},
        claude_config=config,
    )

#!/usr/bin/env python3
"""Create the Coacus virtual environment and install a verified harness."""

from __future__ import annotations

import argparse
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.coacus_install import INSTALL_TARGETS, RETIRED_HARNESSES  # noqa: E402


LANGUAGE_DEPENDENCIES = ("lingua-language-detector==2.2.0", "wordfreq==3.1.1")
CHECK_ENVIRONMENT = (
    "import sys; sys.exit(0 if sys.version_info >= (3, 12) and sys.prefix != sys.base_prefix else 1)"
)


def _run(root: Path, argv: list[str]) -> int:
    try:
        status = subprocess.run(argv, cwd=root, check=False).returncode
    except OSError as exc:
        print(f"Cannot start {argv[0]}: {exc}", file=sys.stderr)
        return 1
    return 128 - status if status < 0 else status


def _can_create_environment(venv: Path, scripts: Path) -> bool:
    if venv.is_symlink() or scripts.is_symlink():
        return False
    if not venv.exists():
        return True
    if not venv.is_dir():
        return False
    config = venv / "pyvenv.cfg"
    if config.is_file() and not config.is_symlink():
        return True
    try:
        return next(venv.iterdir(), None) is None
    except OSError:
        return False


def bootstrap(root: Path, harness: str) -> int:
    """Install the requested harness with the repository virtual environment."""
    if harness in RETIRED_HARNESSES:
        print(
            f"{harness} is retired. Use python scripts/coacus_install.py {harness} --uninstall "
            "to remove an existing Coacus install.",
            file=sys.stderr,
        )
        return 2
    if harness not in (*INSTALL_TARGETS, "all"):
        print(f"Unknown harness: {harness}", file=sys.stderr)
        return 2
    if sys.version_info < (3, 12):
        print("Python 3.12+ is required for the language gate. Install it and retry.", file=sys.stderr)
        return 1

    venv = root / ".venv"
    scripts = Path(sysconfig.get_path("scripts", "venv", vars={"base": str(venv)}))
    executable = "python.exe" if sys.executable.lower().endswith(".exe") else "python"
    python = scripts / executable
    if not python.is_file() and _can_create_environment(venv, scripts):
        print(f"Creating virtual environment at {venv}...", flush=True)
        status = _run(root, [sys.executable, "-m", "venv", str(venv)])
        if status:
            return status

    if not python.is_file() or _run(root, [str(python), "-c", CHECK_ENVIRONMENT]):
        print("Existing .venv requires Python 3.12+ in an isolated environment.", file=sys.stderr)
        print("Recreate it with a compatible interpreter.", file=sys.stderr)
        return 1

    commands = (
        (
            "Installing language-gate dependencies...",
            ["-m", "pip", "install", "--disable-pip-version-check", *LANGUAGE_DEPENDENCIES],
        ),
        ("Rendering Coacus artifacts...", ["scripts/coacus.py", "generate"]),
        (
            f"Installing Coacus into harness: {harness}...",
            ["scripts/coacus_install.py", harness, "--verify-after-install"],
        ),
    )
    for message, command in commands:
        print(message, flush=True)
        status = _run(root, [str(python), *command])
        if status:
            return status

    print("Coacus installation and verification completed successfully!")
    print(f"Virtual environment ready at: {venv}")
    return 0


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    """Parse the harness target and run the shared Python bootstrap."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("harness", nargs="?", default="all", help="target harness or all")
    args = parser.parse_args(argv)
    return bootstrap(root or ROOT, args.harness)


if __name__ == "__main__":
    raise SystemExit(main())

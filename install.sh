#!/usr/bin/env bash
# Coacus Universal Bootstrap Installer (Linux / macOS)
# Locates or installs Python 3.12+, then delegates to the shared bootstrap.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

TARGET_HARNESS="${1:-all}"
case "$TARGET_HARNESS" in
  cursor|command-code)
    echo "$TARGET_HARNESS is retired. Use python3 scripts/coacus_install.py $TARGET_HARNESS --uninstall to remove an existing Coacus install." >&2
    exit 2
    ;;
esac

echo "===================================================="
echo "  Coacus Universal Bootstrap Installer (POSIX)"
echo "===================================================="

# 1. Detect Python 3.12+
PYTHON_BIN=""
for cmd in python3.14 python3.13 python3.12 python3 python; do
  if command -v "$cmd" >/dev/null 2>&1; then
    ver="$("$cmd" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || true)"
    major="${ver%%.*}"
    minor="${ver##*.}"
    if [ -n "$major" ] && [ "$major" -eq 3 ] && [ "$minor" -ge 12 ]; then
      PYTHON_BIN="$cmd"
      echo "✔ Detected compatible Python: $PYTHON_BIN ($ver)"
      break
    fi
  fi
done

# 2. Install Python if missing
if [ -z "$PYTHON_BIN" ]; then
  echo "⚠ No Python >= 3.12 detected on PATH."
  echo "Attempting to install Python via native package manager..."
  if command -v apt-get >/dev/null 2>&1; then
    echo "Using apt-get..."
    sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip
  elif command -v dnf >/dev/null 2>&1; then
    echo "Using dnf..."
    sudo dnf install -y python3 python3-pip
  elif command -v pacman >/dev/null 2>&1; then
    echo "Using pacman..."
    sudo pacman -Sy --noconfirm python python-pip
  elif command -v brew >/dev/null 2>&1; then
    echo "Using Homebrew..."
    brew install python
  else
    echo "❌ Error: Could not automatically install Python 3.12+. Please install Python manually."
    exit 1
  fi
  for cmd in python3.14 python3.13 python3.12 python3 python; do
    if command -v "$cmd" >/dev/null 2>&1 && "$cmd" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
      PYTHON_BIN="$cmd"
      break
    fi
  done
  if [ -z "$PYTHON_BIN" ]; then
    echo "❌ Error: The package manager did not provide Python 3.12+ on PATH. Install it and retry."
    exit 1
  fi
fi

exec "$PYTHON_BIN" scripts/coacus_bootstrap.py -- "$TARGET_HARNESS"

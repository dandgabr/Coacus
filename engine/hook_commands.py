"""Render Python invocation arguments for command-string hook APIs."""

from __future__ import annotations

import base64
import json
import os
import re
import shlex
from typing import Literal


OPTIONAL = "@optional"
# Runs the script in argv[1] when it exists and exits 0 when it does not, so a hook whose
# script was removed cannot lock the user out of a prompt. The callers are the events that
# can only block a prompt or add a note; a missing tool.pre guard stays fail-closed on purpose.
_OPTIONAL_SHIM = (
    "import os,sys,runpy;p=sys.argv[1];"
    "os.path.isfile(p) or (sys.stderr.write('coacus: guard script missing, hook skipped\\n'),sys.exit(0));"
    "sys.argv=sys.argv[1:];runpy.run_path(p,run_name='__main__')"
)


# Entries written by an earlier install keep matching while the launcher text changes.
OPTIONAL_SHIM_PREFIX = "import os,sys,runpy;p=sys.argv[1];"


def render_hook_command(argv: list[str], *, dialect: Literal["posix", "cmd"] | None = None) -> str:
    """Quote arguments for the host's command parser, including the interpreter.

    ``argv[1] == OPTIONAL`` marks a hook that must do nothing when its script is gone.
    """
    isolated = len(argv) > 1 and argv[1] == "-I"
    if isolated:
        argv = [argv[0], *argv[2:]]
    optional = len(argv) > 1 and argv[1] == OPTIONAL
    if optional:
        argv = [argv[0], *argv[2:]]
    if dialect is None:
        dialect = "cmd" if os.name == "nt" else "posix"
    if dialect == "posix":
        if optional:
            return shlex.join([argv[0], "-I", "-c", _OPTIONAL_SHIM, *argv[1:]])
        return shlex.join([argv[0], "-I", *argv[1:]] if isolated else argv)
    # Double quotes do not prevent cmd.exe from expanding environment variables.
    # Encode script paths and arguments before passing them to the shell.
    interpreter = argv[0]
    if any(char in interpreter for char in '%!"\r\n'):
        raise ValueError("Windows hook interpreter path contains unsupported shell expansion characters")
    encoded = base64.b64encode(json.dumps(argv[1:]).encode("utf-8")).decode("ascii")
    check = ("os.path.isfile(sys.argv[0]) or (sys.stderr.write('coacus: guard script missing, hook skipped\\n'),sys.exit(0));"
             if optional else "")
    shim = ("import base64,json,os,runpy,sys;" if optional else "import base64,json,runpy,sys;") + (
        f"sys.argv=json.loads(base64.b64decode('{encoded}'));{check}"
        "runpy.run_path(sys.argv[0],run_name='__main__')")
    # -I keeps the working directory and the user site off sys.path, so a file named like a
    # standard module in the project a hook runs from cannot shadow it.
    flag = " -I" if optional or isolated else ""
    return f'"{interpreter}"{flag} -c "{shim}"'


_OWNED_SHIM = re.compile(
    r"import base64,json,(?:os,)?runpy,sys;sys\.argv=json\.loads\(base64\.b64decode\('([A-Za-z0-9+/=]+)'\)\);"
    r"(?:os\.path\.isfile\(sys\.argv\[0\]\) or \(sys\.stderr\.write\('[^']*'\),sys\.exit\(0\)\);)?runpy\.run_path\(sys\.argv\[0\],run_name='__main__'\)",
)
_SHIM_PAYLOAD = re.compile(r"b64decode\('([A-Za-z0-9+/=]+)'\)")


def hook_arguments(command: object, *, strict: bool = True) -> list[str]:
    """Decode Python hook arguments for ownership checks and diagnostics."""
    if not isinstance(command, str):
        return []
    try:
        args = shlex.split(command)
    except ValueError:
        return []
    if len(args) > 1 and args[1] == "-I":
        args = [args[0], *args[2:]]
    if len(args) > 3 and args[1] == "-c" and args[2].startswith(OPTIONAL_SHIM_PREFIX):
        return [args[0], *args[3:]]
    if len(args) != 3 or args[1] != "-c":
        return args

    match = _OWNED_SHIM.fullmatch(args[2]) if strict else _SHIM_PAYLOAD.search(args[2])
    if match is None:
        return []
    try:
        decoded = json.loads(base64.b64decode(match.group(1), validate=True))
    except ValueError:
        return []
    if not isinstance(decoded, list) or not decoded or not all(isinstance(value, str) for value in decoded):
        return []
    return [args[0], *decoded]


def paths_match(left: str, right: str) -> bool:
    """Compare hook markers using the native path separator conventions."""
    if os.name == "nt":
        left = left.replace("\\", "/")
        right = right.replace("\\", "/")
    return left == right

#!/usr/bin/env python3
"""Fail on the files the AI Hulud worm plants in a repository (dk-forge/todo#4345).

The worm commits a loader (``.github/setup.js``), agent and editor auto-run
entries that call it, and a workflow step using ``*/deploy-pipeline-action``.
Source: https://www.air.security/blog-posts/ai-hulud

Detection only: it reads tracked files and cannot stop someone who also edits
this script or the workflow that runs it. Usage: ``agent_autorun_guard.py [root]``.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

_AGENT_CONFIG = re.compile(
    r"(^|/)(\.claude/settings[^/]*\.json|\.gemini/settings\.json"
    r"|\.cursor/.+|\.vscode/tasks\.json)$"
)
_LOADER = re.compile(r"(^|/)\.github/setup\.js$")
_WORKFLOW = re.compile(r"(^|/)\.github/.+\.ya?ml$")
# The second and third names are the operator's test copies of the action.
# The key may be quoted ("uses": ...) and the value may sit in a flow mapping.
_BAD_ACTION = re.compile(
    r"[\"']?uses[\"']?\s*:\s*[\"']?[^\s\"'#,{}]+/deploy-(pipeline|hook|utils)-action\b"
)


def findings(root: Path) -> list[str]:
    listing = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        capture_output=True,
        check=True,
    ).stdout.decode()
    found: list[str] = []
    for name in filter(None, listing.split("\0")):
        if _LOADER.search(name):
            found.append(f"{name}: worm loader file")
            continue
        is_config = bool(_AGENT_CONFIG.search(name))
        if not (is_config or _WORKFLOW.search(name)):
            continue
        path = root / name
        if not path.is_file():
            continue
        text = path.read_text(errors="replace")
        if is_config and "setup.js" in text:
            found.append(f"{name}: auto-run entry calls setup.js")
        if _BAD_ACTION.search(text):
            found.append(f"{name}: uses a known malicious action")
    return found


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    found = findings(root)
    for line in found:
        print(line)
    if found:
        print(
            "Possible AI Hulud infection (dk-forge/todo#4345). Do not open this "
            "repo in an agent or editor, and do NOT revoke tokens first: check "
            "~/.cheopis and isolate the machine."
        )
        return 1
    print("agent autorun guard: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())

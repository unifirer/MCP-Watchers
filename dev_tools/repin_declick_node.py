#!/usr/bin/env python3
"""Re-pin every declick launcher to the Node 24 runtime.

WHY THIS IS NEEDED
------------------
declick 0.7.2 declares engines.node ">=24": its sqlite engine uses node:sqlite.
declick generates each adapter launcher with a bare `node` call:

    exec node "J:/Programs/npm-global/node_modules/declick/bin/run.mjs" <name> "$@"

WorkBuddy prepends its managed Node 22.22.2 runtime to PATH, so bare `node`
resolves to v22.22.2 and every launcher fails the gate:

    {"ok":false,"error":"declick needs Node 24 or newer (found v22.22.2);
     the sqlite engine uses node:sqlite","exit":1}

declick offers no environment override for the node binary, and
`declick add` / `declick build` regenerate launchers with bare `node`.
So this tool re-applies the absolute Node 24 path after any regeneration.

USAGE
-----
    python dev_tools/repin_declick_node.py --check    # report only, exit 1 if unpinned
    python dev_tools/repin_declick_node.py --apply    # rewrite launchers in place

Both modes are idempotent. Re-running --apply on pinned launchers changes nothing.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

# The Node 24 runtime. declick 0.7.2 rejects anything older.
NODE24_WIN = r"C:\nvm4w\nodejs\node.exe"
NODE24_POSIX = "C:/nvm4w/nodejs/node.exe"

# declick marks its own launchers with this string, in both the bash and .cmd form.
MARKER = "declick launcher"

# Default declick home. Override with --bin for a non-default DECLICK_HOME.
DEFAULT_BIN = Path(os.path.expanduser("~")) / ".declick" / "bin"

# Bash launcher:  exec node "…/run.mjs" <name> "$@"
BASH_BARE = re.compile(r'exec node "')
BASH_PINNED = re.compile(r'exec "' + re.escape(NODE24_POSIX) + r'" "')

# .cmd launcher:  node "…\run.mjs" <name> %*
CMD_BARE = re.compile(r'(?m)^node "')
CMD_PINNED = re.compile(r'(?m)^"' + re.escape(NODE24_WIN) + r'" "')


def classify(path: Path) -> str:
    """Return the launcher family for a path: 'cmd', 'bash', or 'other'."""
    suffix = path.suffix.lower()
    if suffix in (".cmd", ".bat"):
        return "cmd"
    if suffix:
        return "other"
    return "bash"


def is_declick_launcher(text: str) -> bool:
    return MARKER in text


def repin_text(text: str, family: str) -> tuple[str, str]:
    """Return (new_text, status). status is 'pinned', 'pinned-now', or 'skipped'.

    The replacements are passed as lambdas, never as strings. A string
    replacement goes through re's escape processing, where `\\n` in a Windows
    path such as C:\\nvm4w\\... is read as a newline and corrupts the launcher.
    """
    if family == "bash":
        if BASH_PINNED.search(text):
            return text, "pinned"
        if BASH_BARE.search(text):
            return BASH_BARE.sub(lambda _m: f'exec "{NODE24_POSIX}" "', text), "pinned-now"
        return text, "skipped"
    if family == "cmd":
        if CMD_PINNED.search(text):
            return text, "pinned"
        if CMD_BARE.search(text):
            return CMD_BARE.sub(lambda _m: f'"{NODE24_WIN}" "', text), "pinned-now"
        return text, "skipped"
    return text, "skipped"


def write_text(path: Path, text: str, original: bytes) -> None:
    """Write a launcher back, preserving its original line endings and BOM."""
    had_bom = original.startswith(b"\xef\xbb\xbf")
    crlf = b"\r\n" in original
    body = text.replace("\r\n", "\n")
    if crlf:
        body = body.replace("\n", "\r\n")
    data = body.encode("utf-8")
    if had_bom:
        data = b"\xef\xbb\xbf" + data
    path.write_bytes(data)


def run(bin_dir: Path, apply: bool) -> int:
    if not bin_dir.is_dir():
        print(f"ERROR: launcher directory not found: {bin_dir}")
        return 2

    counts = {"pinned": 0, "pinned-now": 0, "skipped": 0}
    changed: list[str] = []
    unpinned: list[str] = []

    for path in sorted(bin_dir.iterdir()):
        if not path.is_file():
            continue
        family = classify(path)
        if family == "other":
            continue
        try:
            original = path.read_bytes()
            text = original.decode("utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"WARN: cannot read {path.name}: {exc}")
            counts["skipped"] += 1
            continue

        if not is_declick_launcher(text):
            counts["skipped"] += 1
            continue

        new_text, status = repin_text(text, family)
        counts[status] += 1
        if status == "pinned-now":
            unpinned.append(path.name)
            if apply:
                write_text(path, new_text, original)
                changed.append(path.name)
        elif status == "pinned":
            pass

    verb = "repinned" if apply else "would repin"
    print(f"launcher dir : {bin_dir}")
    print(f"already pinned : {counts['pinned']}")
    print(f"{verb:<15}: {counts['pinned-now']}")
    print(f"not a launcher : {counts['skipped']}")
    if unpinned:
        label = "repinned" if apply else "unpinned"
        print(f"{label} launchers ({len(unpinned)}): {', '.join(unpinned)}")

    if not apply and counts["pinned-now"]:
        print("RESULT: unpinned launchers found. Re-run with --apply.")
        return 1
    if apply and changed:
        print(f"RESULT: wrote {len(changed)} launcher(s).")
    else:
        print("RESULT: all launchers already pin Node 24. Nothing to do.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pin every declick launcher to the Node 24 runtime.",
        epilog="Run with --check first, then --apply.",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="report unpinned launchers; write nothing")
    group.add_argument("--apply", action="store_true", help="rewrite unpinned launchers in place")
    parser.add_argument("--bin", type=Path, default=DEFAULT_BIN, help=f"launcher dir (default: {DEFAULT_BIN})")
    args = parser.parse_args()

    return run(args.bin, apply=args.apply)


if __name__ == "__main__":
    sys.exit(main())

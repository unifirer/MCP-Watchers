#!/usr/bin/env python3
"""Windows-side ACP cwd adapter.

Gas City (gc) runs inside WSL and sends ACP `session/new` with a WSL
work_dir, for example:
    /tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers

The Windows jcode.exe rejects any cwd that is not a Windows absolute path:
    ACP cwd must be absolute: /tmp/docker-desktop-root/...

This shim sits between gc and jcode.exe. It rewrites the `cwd` field of
ACP requests from the WSL host-mount form to the Windows drive form.
Everything else passes through byte for byte.

Mapping:  /tmp/docker-desktop-root/run/desktop/mnt/host/<d>/<rest>
          -> <D>:\\<rest with / -> \\>
"""

import json
import os
import shutil
import subprocess
import sys
import threading

HOST_MOUNT = "/tmp/docker-desktop-root/run/desktop/mnt/host/"

TARGET = os.environ.get("ACP_CWD_SHIM_TARGET", "jcode.exe")


def wsl_mount_to_windows(path):
    """Convert a WSL docker-desktop host-mount path to Windows form.

    Returns None when the path is not in host-mount form.
    """
    if not path:
        return None
    p = path.replace("\\", "/")
    if not p.startswith(HOST_MOUNT):
        return None
    rest = p[len(HOST_MOUNT):]
    if len(rest) < 1:
        return None
    drive = rest[0]
    if not drive.isalpha():
        return None
    tail = rest[1:].lstrip("/")
    out = drive.upper() + ":\\"
    if tail:
        out += tail.replace("/", "\\")
    return out


def rewrite_request(obj):
    """Rewrite cwd in an ACP request in place. Returns True if changed."""
    if not isinstance(obj, dict):
        return False
    params = obj.get("params")
    if not isinstance(params, dict):
        return False
    cwd = params.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        return False
    mapped = wsl_mount_to_windows(cwd)
    if mapped is None:
        return False
    params["cwd"] = mapped
    return True


def pump_requests(src, dst, label):
    """cwd -> agent: rewrite each JSON line, then forward."""
    try:
        for raw in src:
            line = raw.rstrip(b"\r\n")
            if not line.strip():
                continue
            out = line
            try:
                obj = json.loads(line.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                obj = None
            if obj is not None:
                try:
                    if rewrite_request(obj):
                        out = json.dumps(obj, separators=(",", ":")).encode("utf-8")
                except Exception:
                    out = line
            dst.write(out + b"\n")
            dst.flush()
    except (BrokenPipeError, OSError):
        pass
    finally:
        try:
            dst.close()
        except OSError:
            pass


def pump_passthrough(src, dst):
    """agent -> gc: forward untouched."""
    try:
        shutil.copyfileobj(src, dst)
        dst.flush()
    except (BrokenPipeError, OSError):
        pass
    finally:
        try:
            dst.close()
        except OSError:
            pass


def main(argv):
    cmd = [TARGET] + argv[1:]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=None,
        bufsize=0,
    )

    t1 = threading.Thread(
        target=pump_requests,
        args=(sys.stdin.buffer, proc.stdin, "req"),
        daemon=True,
    )
    t2 = threading.Thread(
        target=pump_passthrough,
        args=(proc.stdout, sys.stdout.buffer),
        daemon=True,
    )
    t1.start()
    t2.start()

    rc = proc.wait()
    t2.join(timeout=2)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))

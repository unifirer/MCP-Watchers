"""Negative control: same ACP call straight to jcode.exe, no shim."""
import json
import subprocess
import sys
import threading
import time

WSL_CWD = "/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers"

proc = subprocess.Popen(
    ["jcode.exe", "acp"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
)
seen, lock = [], threading.Lock()


def reader():
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").strip()
        if line:
            with lock:
                seen.append(line)


threading.Thread(target=reader, daemon=True).start()


def send(obj):
    proc.stdin.write((json.dumps(obj) + "\n").encode())
    proc.stdin.flush()


def wait_for(rid, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        with lock:
            snap = list(seen)
        for line in snap:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("id") == rid:
                return o
        time.sleep(0.2)
    return None


send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
      "params": {"protocolVersion": 1, "clientInfo": {"name": "gc", "version": "1.0"}}})
wait_for(1)
send({"jsonrpc": "2.0", "method": "initialized"})
send({"jsonrpc": "2.0", "id": 2, "method": "session/new",
      "params": {"cwd": WSL_CWD, "mcpServers": []}})
res = wait_for(2)

if res is None:
    print("no response")
    rc = 2
elif "error" in res:
    print("session/new -> ERROR:", json.dumps(res["error"]))
    rc = 0  # expected: rejection confirms the defect without the shim
else:
    print("session/new -> OK (unexpected):", json.dumps(res.get("result"))[:200])
    rc = 1

try:
    proc.stdin.close()
except OSError:
    pass
try:
    proc.wait(timeout=10)
except subprocess.TimeoutExpired:
    proc.kill()

print()
print("RESULT:", "PASS (defect reproduced without shim)" if rc == 0 else "FAIL")
sys.exit(rc)

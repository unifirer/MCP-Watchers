"""End-to-end: drive jcode via the shim with a WSL cwd, prove the session opens."""
import json
import os
import subprocess
import sys
import threading
import time

SHIM = r"J:\audio\MCP-Watchers\tools\acp_cwd_shim.py"
WSL_CWD = "/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers"
EXPECT = r"J:\audio\MCP-Watchers"

env = dict(os.environ)
env["ACP_CWD_SHIM_TARGET"] = "jcode.exe"

proc = subprocess.Popen(
    [sys.executable, SHIM, "acp"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    bufsize=0,
    env=env,
)

seen = []
lock = threading.Lock()


def reader():
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        with lock:
            seen.append(line)


t = threading.Thread(target=reader, daemon=True)
t.start()


def send(obj):
    proc.stdin.write((json.dumps(obj) + "\n").encode())
    proc.stdin.flush()


def wait_for(pred, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        with lock:
            snapshot = list(seen)
        for line in snapshot:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if pred(obj):
                return obj
        time.sleep(0.2)
    return None


send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
      "params": {"protocolVersion": 1, "clientInfo": {"name": "gc", "version": "1.0"}}})
init = wait_for(lambda o: o.get("id") == 1)
print("initialize ->", "OK" if init and "result" in init else init)

send({"jsonrpc": "2.0", "method": "initialized"})

# The critical call: WSL cwd, which jcode.exe rejects without the shim.
send({"jsonrpc": "2.0", "id": 2, "method": "session/new",
      "params": {"cwd": WSL_CWD, "mcpServers": []}})
new = wait_for(lambda o: o.get("id") == 2)
if new is None:
    print("session/new -> TIMEOUT")
    rc = 1
elif "error" in new:
    print("session/new -> ERROR", json.dumps(new["error"]))
    rc = 1
else:
    sid = (new.get("result") or {}).get("sessionId")
    print("session/new -> OK sessionId=%r" % (sid,))
    rc = 0

try:
    proc.stdin.close()
except OSError:
    pass
try:
    proc.wait(timeout=10)
except subprocess.TimeoutExpired:
    proc.kill()

err = proc.stderr.read().decode("utf-8", "replace").strip()
if err:
    print("--- stderr ---")
    print(err[:2000])

print()
print("RESULT:", "PASS" if rc == 0 else "FAIL")
sys.exit(rc)

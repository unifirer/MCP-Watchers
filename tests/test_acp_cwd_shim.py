import importlib.util
import sys

spec = importlib.util.spec_from_file_location(
    "shim", r"J:\audio\MCP-Watchers\tools\acp_cwd_shim.py"
)
shim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shim)

CASES = [
    ("/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers",
     r"J:\audio\MCP-Watchers"),
    ("/tmp/docker-desktop-root/run/desktop/mnt/host/c/Users/yuni/Desktop/xerj-helper",
     r"C:\Users\yuni\Desktop\xerj-helper"),
    ("/tmp/docker-desktop-root/run/desktop/mnt/host/c/Users/yuni/Desktop/sex and culture",
     r"C:\Users\yuni\Desktop\sex and culture"),
    ("/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-updater",
     r"J:\audio\MCP-updater"),
    ("/tmp/docker-desktop-root/run/desktop/mnt/host/d", "D:\\"),
    # non host-mount paths must be left alone
    ("/home/user/project", None),
    ("J:\\audio\\MCP-Watchers", None),
    ("", None),
    ("/tmp/docker-desktop-root/run/desktop/mnt/host/1bad", None),
]

fail = 0
for src, want in CASES:
    got = shim.wsl_mount_to_windows(src)
    ok = got == want
    if not ok:
        fail += 1
    print("%-4s %r -> %r (want %r)" % ("PASS" if ok else "FAIL", src, got, want))

# request rewriting
req = {"jsonrpc": "2.0", "id": 2, "method": "session/new",
       "params": {"cwd": "/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers",
                  "mcpServers": []}}
changed = shim.rewrite_request(req)
print("%-4s rewrite_request changed=%s cwd=%r" % (
    "PASS" if changed and req["params"]["cwd"] == r"J:\audio\MCP-Watchers" else "FAIL",
    changed, req["params"]["cwd"]))

req2 = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}}
changed2 = shim.rewrite_request(req2)
print("%-4s no-cwd request untouched=%s" % ("PASS" if not changed2 else "FAIL", not changed2))

print()
print("failures:", fail)
sys.exit(1 if fail else 0)

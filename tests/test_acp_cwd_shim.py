"""Tests for tools/acp_cwd_shim.py.

The shim path is resolved relative to this file so the suite collects on
any machine. The previous version hardcoded J:\\audio\\MCP-Watchers and
ran its checks at import time, which broke collection everywhere else.
"""
import importlib.util
from pathlib import Path

import pytest

_SHIM_PATH = Path(__file__).resolve().parent.parent / "tools" / "acp_cwd_shim.py"
_spec = importlib.util.spec_from_file_location("acp_cwd_shim", _SHIM_PATH)
shim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shim)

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


@pytest.mark.parametrize("src,want", CASES)
def test_wsl_mount_to_windows(src, want):
    assert shim.wsl_mount_to_windows(src) == want


def test_rewrite_request_rewrites_cwd():
    req = {"jsonrpc": "2.0", "id": 2, "method": "session/new",
           "params": {"cwd": "/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers",
                      "mcpServers": []}}
    assert shim.rewrite_request(req) is True
    assert req["params"]["cwd"] == r"J:\audio\MCP-Watchers"


def test_rewrite_request_without_cwd_untouched():
    req2 = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}}
    assert shim.rewrite_request(req2) is False

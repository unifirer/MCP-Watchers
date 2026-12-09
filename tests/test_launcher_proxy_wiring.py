# tests/test_launcher_proxy_wiring.py
import pathlib, re, yaml


ROOT = pathlib.Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1"
BRIDGE = ROOT / "dev_tools/gm-ollama-bridge.ps1"
TOGGLE = ROOT / "dev_tools/gm-semantic-toggle.ps1"
START = ROOT / "###2.llm_fallback_proxy.py"
REPOWISE_CFG = ROOT / ".repowise/config.yaml"

def _read(p): return p.read_text(encoding="utf-8", errors="ignore")

def test_gm_semantic_build_uses_proxy_not_direct_nous():
    src = _read(LAUNCHER)
    # Desired: gm run talks to fallback proxy at 11436, not inference-api.nousresearch.com
    assert '127.0.0.1:11436' in src or 'LLM_PROXY_PORT' in src or 'LLM_PROXY_BASE' in src, \
        "launcher must route gm through fallback proxy (11436), not direct NOUS_BASE_URL"
    # Must not hard-wire direct Nous base inside Invoke-GmSemanticBuild after fix
    block = re.search(r'function Invoke-GmSemanticBuild[\s\S]{0,4000}?\$runArgs\s*=\s*@\([^)]*\)', src)
    assert block, "Invoke-GmSemanticBuild block not found"
    snippet = block.group(0)
    assert 'NOUS_BASE_URL' not in snippet or '11436' in snippet, \
        "Invoke-GmSemanticBuild still points at NOUS_BASE_URL instead of proxy"

def test_repowise_watch_wired_to_proxy():
    src = _read(LAUNCHER)
    # Code side first: the launcher must gate the proxy before the repowise
    # watch, so a launcher regression is reported as such instead of being
    # masked by the config assertion below.
    # Launcher must gate proxy before repowise watch (not fire repowise watch blindly)
    assert "Ensure-LlmProxyRunning" in src, "launcher must gate fallback proxy before repowise watch"
    gw_idx = src.find("Ensure-LlmProxyRunning")
    rw_idx = src.find('Start-WatcherDetached "repowise"')
    assert gw_idx != -1 and rw_idx != -1 and gw_idx < rw_idx, "proxy gate must precede repowise watch"
    # Config side: repowise must reach its LLM through the 11436 fallback proxy.
    # .repowise/config.yaml is the repowise MCP's own LLM-routing config, so this
    # test REPORTS the gap rather than writing it -- changing an MCP's LLM
    # endpoint is a decision for the operator, not a side effect of a test run.
    cfg = yaml.safe_load(_read(REPOWISE_CFG))
    assert cfg.get("litellm", {}).get("base_url") == "http://127.0.0.1:11436/v1", (
        "repowise is NOT routed through the 11436 fallback proxy: "
        ".repowise/config.yaml has no litellm.base_url (provider=%r model=%r). "
        "This is MCP LLM-routing config -- reported, not applied."
        % (cfg.get("provider"), cfg.get("model"))
    )

def test_bridge_upstream_points_to_local_ollama():
    # The bridge is the LOCAL-model path: gm cannot use a local Ollama model
    # directly (verified 2026-12-09 on gm 0.19.3: direct -> "Semantic: 0 nodes";
    # via this bridge -> 5 nodes on a 2-file corpus). Its upstream must be the
    # local Ollama server on 127.0.0.1:12134, not the remote fallback proxy at
    # 11436 (that proxy has no local tier and does no response rewriting, and
    # a restored bridge pointing there would silently serve remote models
    # through a local-model name), and not the stale 13000 upstream.
    assert BRIDGE.exists(), "dev_tools/gm-ollama-bridge.ps1 must ship with this checkout"
    src = _read(BRIDGE)
    assert 'UPSTREAM = "http://127.0.0.1:12134"' in src, "gm-ollama-bridge UPSTREAM must be local Ollama (12134)"
    assert 'UPSTREAM = "http://127.0.0.1:11436"' not in src, "bridge must not point at the remote fallback proxy (11436)"
    assert '127.0.0.1:13000' not in src, "bridge still points at stale 13000"
    assert 'def rewrite_response' in src, "bridge must keep gm schema rewriting for local models"
    assert 'reqobj["temperature"] = 0' in src, "bridge must force deterministic local extraction"

def test_launcher_and_toggle_route_local_model_through_bridge():
    # The bridge is used ONLY when the semantic mode changes to "local".
    # Neither the launcher daemon nor the manual toggle may send a local
    # model straight to the remote proxy, and neither may start the bridge
    # on the remote "on" route. MCPW_GM_LOCAL_MODEL only picks WHICH local
    # model the bridge serves; it must never enable the route by itself.
    # The remote default (mode "on", legacy truthy spellings, absent file)
    # must stay on the 11436 Ember/Solar proxy path.
    launcher = _read(LAUNCHER)
    assert 'function Start-GmBridge' in launcher, "launcher must own the optional local bridge startup"
    assert 'function Get-GmSemanticMode' in launcher, "launcher must read the semantic mode value"
    assert "$semanticMode -eq 'local'" in launcher, "launcher must gate the local route on mode local"
    assert 'if ($isLocalMode -and $semanticOn)' in launcher, "launcher must start the bridge only in local mode"
    assert 'if ($semanticOn -and $localModel)' not in launcher, "env var alone must never enable the local route"
    assert 'dev_tools\\gm-ollama-bridge.ps1' in launcher, 'launcher must spawn dev_tools/gm-ollama-bridge.ps1 for local builds'
    toggle = _read(TOGGLE)
    assert "'local'" in toggle, "toggle must accept the local semantic mode"
    assert '$isLocalMode' in toggle, "toggle must gate the bridge on local mode"
    assert 'if ($localModel) {' not in toggle, "toggle must not enable the bridge from the env var alone"
    assert 'gm-ollama-bridge.ps1' in toggle, "toggle -Force must start the local bridge for local builds"

def test_start_script_probes_canonical_port():
    src = _read(START)
    assert '11436' in src or 'LLM_PROXY_PORT' in src, "###2.llm_fallback_proxy.py must use canonical port 11436"

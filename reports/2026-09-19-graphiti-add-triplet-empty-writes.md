# Graphiti: `add_triplet` reports success but leaves the graph unreachable

Date: 2026-09-19 (NZT). Scope: diagnosis only — **no config or model was changed.**

## Summary

The premise "the LLM silently produces nothing" is **wrong**. The LLM enrichment
pipeline is healthy. `add_triplet` is simply the wrong tool: it performs a bare DB
write with no enrichment step at all, and on FalkorDB it writes to a graph that
search never reads.

Verified live against the running stack (`graphiti-mcp` :8002 → `mcp_proxy.py` :8004).

## What is actually true of each symptom

| Symptom | Verdict | Evidence |
| --- | --- | --- |
| `add_triplet` returns "Triplet added" with valid UUIDs | Correct — the write really happens | Nodes appear in FalkorDB |
| Node summaries are `""` | **By design** | `add_triplet` has no summary parameter. `mcp_server/src/graphiti_mcp_server.py:957-976` builds `EntityNode(uuid, name, group_id, created_at)` only |
| `search_memory_facts` returns "No relevant facts found" | **Real bug** | see "Root cause" |
| LLM enrichment silently produces nothing | **False** | `add_memory` produced real summaries, labels and facts |

## Root cause of the search failure

FalkorDB stores **one graph per `group_id`** (`GRAPH.LIST` → `main`, `mcp-tooling`,
`dbg66439`, `mem66764`, …). `graphiti.py` scopes each request to the right graph via:

```python
# graphiti.py:1031-1041  _resolve_request_scope
if group_id == self.driver._database:
    return group_id, self.driver, self.clients
driver = self.driver.clone(database=group_id)   # per-group graph
```

Callers of `_resolve_request_scope`: **only** `add_episode` (line 1139) and
`add_episode_bulk` (line 1365).

`add_triplet` (defined at `graphiti.py:1704`) **never calls it** — it uses
`self.driver` directly, i.e. the shared `default_db` graph. Search, however, clones
to `database=group_id`. Result:

- write → `default_db`
- read  → graph `<group_id>` (empty)

The triplet is durable and permanently invisible. This is upstream issue class
`graphiti-core` #1676 — the very bug the docstring at `graphiti.py:1018-1024` says
was fixed for `add_episode`, but the fix was never applied to `add_triplet`.

### Measured

| group_id | how written | nodes in `default_db` | nodes in group graph | `search_nodes` |
| --- | --- | --- | --- | --- |
| `dbg66439` | `add_triplet` | 2 | **0** | No relevant nodes found |
| `mem66764` | `add_memory` | 0 | 5 (Episodic + 4 Entity) | found, with summaries |
| `task1_verify` | (legacy) | 2 | graph absent | No relevant nodes found |
| `vad_test` | (legacy) | 2 | graph absent | No relevant nodes found |
| `mcp-tooling` | `add_memory` | 6 | 36 | found |

Also observed: **searching a group creates an empty graph for it** — `task1_verify`
and `vad_test` appeared in `GRAPH.LIST` only after they were searched.

## Proof the LLM path works

`add_memory` on a fresh group, polling every 10 s:

- t+20 s — episode materialised (queue worker; `Completed add_episode in 67980 ms`)
- node `Worky` → `summary: "Worky debugged Graphiti on 2026-09-19"`, labels `["Entity","Person"]`
- `search_memory_facts` → `"add_triplet bypasses episode extraction, so no LLM enrichment ever runs for add_triplet"`

Direct probes, all healthy:

- LiteLLM `:4000` structured-output call → HTTP 200 with valid JSON content
- embedder `:8003` → HTTP 200, 384-dim vectors
- both reachable from inside the container via `host.docker.internal`
- 208 LLM calls in container logs, all `200 OK`, zero tracebacks

## Model configuration (surfaced, not changed)

Per the standing constraint no model was touched. For the record, the **live** model is
`meituan/longcat-2.0:free`, set in the container's `/app/mcp/config/config.yaml`
(`CONFIG_PATH=/app/mcp/config/config.yaml`). The local files are **not loaded**:

- `mcp_server/config/config-litellm.yaml` → `poolside/laguna-xs-2.1:free`
- `mcp_server/config/config-docker-litellm.yaml` → `${MODEL_NAME:poolside/laguna-xs-2.1:free}`
- `.bak-2026-09-17` → `poolside/laguna-s-2.1:free`; `.bak-2026-09-18-surplus` → `surplus 4.1`

Editing those local files has no effect on the running server.

## Recommendation

1. **Stop using `add_triplet`.** Use `add_memory` (which runs `add_episode`) for
   anything that must be searchable. It is async: poll ~20–70 s before reading back.
2. `add_triplet` returns `"added"` — treat that as "row written", never "indexed".
3. Do not patch the local `C:\Users\yuni\AppData\Local\Programs\graphiti-mcp\graphiti_core`
   to fix this: the running server is the docker image's own copy, so a local edit
   changes nothing. The fix belongs upstream in `graphiti-core`.
4. Note the parameter name difference when scripting: writes use `group_id`
   (singular), reads use `group_ids` (plural). Passing `group_id` to a read is
   silently ignored and falls back to the default group — it will appear to return
   data from the wrong graph.

## Repro scripts

`C:\Temp\graphiti_repro2.py` (add_triplet vs add_memory), `graphiti_probe3.py`,
`graphiti_poll.py`, `graphiti_recheck.py`, `graphiti_workaround.py`.

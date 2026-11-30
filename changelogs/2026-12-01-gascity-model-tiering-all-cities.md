# Gas City model tiering across all four cities (2026-12-01)

## Goal

Retier every Gas City agent to `deepseek-v4.1-flash-1017` on the
`surplus-intelligence` jcode provider, with the `gascity-model-tiers`
high/med/low tiers mapped to reasoning effort max/high/low.

## Root cause of the blocker

`[[patches.rigs]]` silently drops an `agent` sub-list. In
`internal/config/patch.go`, `RigPatch` has exactly seven fields: `name`,
`path`, `prefix`, `default_branch`, `suspended`, `suspended_on_start`,
`formula_vars`. There is no `agent` field, so a nested
`[[patches.rigs.agent]]` block decodes to nothing and `gc config show`
never reports an error.

Rig-scoped agent patches are a **flat** `[[patches.agent]]` list that
carries a `rig` targeting key (the newer name for the legacy `dir` key).
`applyAgentPatch` resolves `qualifiedNameFromPatch(rig, name)` against
`AgentMatchesIdentity`, so `rig = "<rig name>"` plus `name = "<agent>"`
is the only working form. `rig = "*"` matches every rig plus city scope.

Verified against `internal/config/patch.go` at gascity commit `095eed9`.

## Tier carriers

Three provider profiles in `C:\Users\yuni\.jcode\config.toml`:

- `surplus-gc-high`: model `deepseek-v4.1-flash-1017`, `reasoning_effort = "max"`
- `surplus-gc-med`: same model, `reasoning_effort = "high"`
- `surplus-gc-low`: same model, `reasoning_effort = "low"`

Each profile needs `supports_reasoning_effort = true` on the provider and
`reasoning_effort` at model level.

`jcode acp` honors `--provider-profile` only when it owns its daemon,
which requires a dedicated `--socket`. One socket per tier is enough:
agents in the same tier share one daemon and one profile. Hence the
three `jcode-high|med|low` providers in each city config carry
`args_append = ["--socket", "...jcode-gc-<tier>.sock", "--provider-profile", "surplus-gc-<tier>"]`.

## Tier assignments

Identical across all four cities. 52 agents each:

| Tier | Effort | Count | Roles |
|---|---|---|---|
| high | max | 19 | mayor, planners, design author, implementation worker/reviewer, all synthesizers, quality judge, adversarial, security, architecture, ce-plan, ce-work |
| med | high | 24 | scoped reviewers (all `ce-*-reviewer` except the high set), task decomposer, gap analyst, issue triager, publisher, pool workers |
| low | low | 9 | dog patrol, run-operator, ce-code-review-selector, ce-deployment-verification-agent, ce-learnings-researcher, ce-previous-comments-reviewer, ce-project-standards-reviewer |

## Files changed

- `C:\Users\yuni\.jcode\config.toml` (backup `.bak-tiers-20261201`)
- `J:\audio\MCP-Watchers\city.toml` (backup `.bak-tiers-20261201`)
- `C:\Users\yuni\Desktop\xerj-helper\city.toml` (backup `.bak-tiers-20261201`)
- `C:\Users\yuni\Desktop\sex and culture\city.toml` (backup `.bak-tiers-20261201`)
- `J:\audio\MCP-updater\city.toml` (backup `.bak-tiers-20261201`)

## Verification

`gc config show` exit 0 for all four cities, run from each city directory
(`gc.cmd` collides with the PowerShell `Get-Content` alias, and the
`--city` flag does not survive an unquoted path with spaces).

Result for every city: 52 agents, 19 `jcode-high` / 24 `jcode-med` /
9 `jcode-low`, zero agents on plain `jcode`, no warnings or errors.

## Gotchas

- Use `C:\Users\yuni\go\bin\gc.cmd` explicitly in PowerShell, and pass
  the city through `-WorkingDirectory` rather than `--city`.
- Do not nest agent patches under `[[patches.rigs]]`.
- Model-level `reasoning_effort` is ignored without provider
  `supports_reasoning_effort = true`.

## Next step

Return to the original objective: Gas City ACP cwd fix and bead
execution, per
`J:\audio\MCP-Watchers\changelogs\2026-11-30-gascity-acp-cwd-fix-handover.md`.
`gc start` still fails on a missing `dolt` dependency.

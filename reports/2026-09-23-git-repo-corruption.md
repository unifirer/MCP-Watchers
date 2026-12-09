# Git repository corruption in `J:\audio\MCP-Watchers`

**Date:** 2026-09-23
**Status:** diagnosed only. **No repair attempted.** Read-only forensics.

## Symptom

`git diff`, `git log`, and `git rev-list` fail:

```
fatal: unable to read 5797d54eb54f68dc6b1528ce5215f62fc5f8c5b1
fatal: Could not read 42aa9514cf3291e29b7239a172c4a54ee595e9da
fatal: Failed to traverse parents of commit 9c706b623925f8987c1679195321200b54c02fbb
```

This is not one lost object. `git fsck` reports invalid ref pointers and dozens
of invalid reflog entries, and **every branch truncates at a missing ancestor**.

## What is intact

- **The working tree.** 82 pending changes, all present on disk.
- **One staged change** — `###1.watchers_...ps1` is staged as modified (`M` in
  column 1). `git status` works, so the index and the HEAD tree are readable.
- **All five local branch refs exist**, three of them pointing at objects that
  are present and readable.
- Nothing is pruned or garbage: `git count-objects -v` reports
  `prune-packable: 0`, `garbage: 0`. No cleanup has run that would have
  destroyed data.

**No work in the working tree is at risk.** The damage is confined to *history*.

## What is damaged

`git fsck`:

```
error: refs/heads/fixtests2-20260919-2045: invalid sha1 pointer 4f84c0007b0e4d4f364f30532619ba8c2b0cda0e
error: refs/heads/mcpw-01k-remove-tier5:    invalid sha1 pointer 2baebbbc5398b93bbacc342e6fff3d2f96fb44ad
error: HEAD: invalid reflog entry 4f84c000... (x2)
error: HEAD: invalid reflog entry 2daae992... (x2)
error: HEAD: invalid reflog entry 61551f85... (x2)
error: HEAD: invalid reflog entry 27e8fc37... (x2)
error: HEAD: invalid reflog entry 165e967f... (x2)
error: HEAD: invalid reflog entry 6a1e16f6... (x2)
error: HEAD: invalid reflog entry 7741a2d9... (x2)
error: HEAD: invalid reflog entry 5d176e20... (x2)
error: HEAD: invalid reflog entry 73fa6993... (x2)
error: HEAD: invalid reflog entry 121bd5f8... (x2)
error: HEAD: invalid reflog entry 000648ae... (x2)
error: HEAD: invalid reflog entry 4891fe0a... (x2)
error: HEAD: invalid reflog entry 3bc8309c... (x2)
```

Note "invalid sha1 pointer" here means *points at a nonexistent object*, not
*malformed sha* — `2baebbbc` is a real commit that exists on both remotes.

Every branch walks a few commits and then dies:

| Ref | Tip | Tip readable? | Traversal stops at |
|---|---|---|---|
| `mcpw-beads-sweep-20260921` (**HEAD**) | `9c706b62` | yes | `42aa9514` missing |
| `main` | `c8b1af3d` | yes (87 commits) | `514ab65a` missing |
| `mcpw-sweep-20260920-1305` | `c35c139d` | yes | `5ed011fa` missing |
| `mcpw-01k-remove-tier5` | `2baebbbc` | **no** | object absent |
| `fixtests2-20260919-2045` | `4f84c000` | **no** | object absent |

## Recoverability — the remotes have the objects

Two remotes are configured and both are reachable (verified with read-only
`git ls-remote`, `GIT_TERMINAL_PROMPT=0`):

| Branch | local | github | gitlab |
|---|---|---|---|
| `main` | `c8b1af3d` | `61551f85` | `e758f6b9` |
| `mcpw-beads-sweep-20260921` | `9c706b62` (HEAD) | `7c8daeff` | `7c8daeff` |
| `mcpw-01k-remove-tier5` | `2baebbbc` (**missing locally**) | `2baebbbc` ✅ | `2baebbbc` ✅ |
| `mcpw-sweep-20260920-1305` | `c35c139d` | — | — |
| `fixtests2-20260919-2045` | `4f84c000` (**missing locally**) | — | — |
| `recovered-20260918-2316` | — | `074f77ff` | `074f77ff` |

Two consequences:

1. **`mcpw-01k-remove-tier5` is fully recoverable** — both remotes hold
   `2baebbbc`. A fetch restores it and the ref becomes valid with no edit.
2. **Ancestors of the remote tips are recoverable.** A fetch brings back every
   object reachable from `61551f85` / `e758f6b9` / `7c8daeff` / `074f77ff`,
   which is what `main`, HEAD and the sweep branch are currently missing.

**Likely unrecoverable:** `fixtests2-20260919-2045` (`4f84c000`). It is on
neither remote and is not in the local object store. That branch's content
appears gone. Its name follows the flat convention AGENTS.md mandates
(`fixtests-20260918-105800`), so it was a test branch — but that is an
assumption, not a verified fact.

There are no local remote-tracking refs at all (`git branch -r` is empty), so
the repo has never fetched from these remotes in its current state.

## Root cause — this is a volume problem, and it is recurring

This is the **third** recorded instance of `J:` losing git state, and the
mechanisms differ, which points at the volume rather than at git:

1. **`mcpw-sr4`** (documented in AGENTS.md) — slash-named branches are silently
   discarded. `git branch a/b HEAD` exits 0, prints nothing, writes
   `.git/logs/refs/heads/a/b`, and never creates `.git/refs/heads/a/`.
2. **`recovered-20260918-2316`** exists on *both* remotes — a recovery branch
   from 2026-09-18, i.e. **five days ago**. Someone has already recovered this
   repo once.
3. **Today** — commit objects absent while the refs and reflogs that name them
   survive. Refs written, objects lost.

The pattern is consistent: writes to `.git` on `J:` are partially landing.
AGENTS.md already concludes `mcpw-sr4` "is volume-level, not a git setting".
Today's evidence supports extending that conclusion to object writes.

## Do not do this

These can turn a recoverable repo into an unrecoverable one:

- **`git gc`** / **`git repack -a -d`** — repacking a repo with missing objects
  and a corrupt reflog risks dropping the reflog, which is the only local record
  of some commits.
- **`git prune`** / **`git fsck --lost-found`** — nothing is currently prunable
  (`prune-packable: 0`); leave it that way.
- **`git update-ref -d` on the two broken refs** — the *branch content* is
  already gone, but deleting the ref destroys the pointer, and with it the only
  local evidence of the sha to look for on a remote or in a backup.
- **`git reset` / `checkout` / `stash`** — 82 pending changes including a staged
  edit exist only in the working tree and index.

## Safe recovery runbook

Step 0 is the only step that must happen first, and it is not a git command.

```bash
# 0. Preserve the only unprotected work. Copy the whole tree somewhere off J:.
robocopy J:\audio\MCP-Watchers <off-volume-target>\MCP-Watchers-20260923 /E /COPYALL
#    Then, separately, record the pending changes:
git -C J:\audio\MCP-Watchers status --porcelain > <off-volume-target>\pending-20260923.txt
git -C J:\audio\MCP-Watchers diff HEAD > <off-volume-target>\pending-20260923.diff
```

```bash
# 1. Non-destructive: fetch ADDS objects, deletes nothing.
#    github and gitlab disagree on main (61551f85 vs e758f6b9) - fetch both.
git fetch github
git fetch gitlab

# 2. Verify the damage is repaired before touching any ref.
git fsck --no-progress          # reflog errors may remain; object errors should not
git log --oneline main | head   # must now traverse
git log --oneline HEAD | head   # must now traverse
git cat-file -t 42aa9514cf3291e29b7239a172c4a54ee595e9da   # must print: commit

# 3. Re-check the previously-broken refs.
git cat-file -t 2baebbbc5398b93bbacc342e6fff3d2f96fb44ad   # commit => fixed by fetch
git cat-file -t 4f84c0007b0e4d4f364f30532619ba8c2b0cda0e   # if it still fails, this branch is lost
```

Decisions that are **yours, not mine** — which is why I stopped here:

1. **Which `main` is canonical?** github and gitlab point at different commits
   (`61551f85` vs `e758f6b9`; note `e758f6b9` is this repo's current
   `ORIG_HEAD`). Fetching both is safe; choosing which to build on is not
   something I should decide.
2. **Local `main` (`c8b1af3d`) is a third value**, distinct from both remotes —
   so there is unpushed local history on `main` too. Worth checking what it is
   before any reset.
3. **What to do with `fixtests2-20260919-2045`** if its object never returns:
   leave the broken ref (harmless but noisy in every `fsck`) or delete it
   (destroys the pointer). Your call.
4. **Follow the existing convention?** The repo already has a
   `recovered-YYYYMMDD-HHMM` branch from the previous incident. If the answer is
   "recover onto a fresh branch again", say so and I will follow that pattern.

## Interaction with the Python port

Independent of the port, but relevant to it: AGENTS.md's portability rule says
to use `${VAD_WORKSPACE_ROOT}` and never hardcode paths, and this repo already
carries `dev_tools\New-VerifiedGitBranch.ps1` to make a missing ref fail loudly.
If `J:` is losing object writes as well as ref writes, then **the port's
verification story inherits the same hazard** — a `git`-based acceptance check
is not trustworthy on this volume. Prefer checks that read files directly over
checks that read history.

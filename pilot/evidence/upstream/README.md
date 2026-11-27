# Upstream source at the exact versions that ran

Why this folder exists: if a vendor later changes the code (for example to fix the behaviour we
measured), we still hold the code of the build that ran, and anyone can check, without trusting us,
that it is byte-identical to the vendor's own commit.

`INDEX.md` lists the six components, their commits and how each commit was tied to the build that ran.

| Folder | What the build was used for |
|---|---|
| `gitea-mcp-1.13.0/` | MCP server of the measured (P) configuration: resolves the linked issues returned by `issue_read get_blocked_by / get_blocking` |
| `gitea-1.22.6/` | Backend of the measured configuration: issue-dependency API |
| `toolhive-0.66.0/` | Gateway 1: `thv`, Cedar authorization of MCP `tools/call` |
| `agentgateway-1.7.0/` | Gateway 2: MCP authorization + CEL rules over `mcp.tool.arguments` |
| `nextcloud-mcp-server-0.213.3/` | (P)-negative contrast: MCP server for Nextcloud (v0.213.3; `check_nextcloud_mcp_image.py` compares the image vm-c ran with this source) |
| `nextcloud-server-30.0.17/` | (P)-negative contrast: Nextcloud server |

Each folder holds:
- `source.tar.gz` (or `source.tar.gz.part-NN`, split below GitHub's size warning): the whole tree of the
  upstream commit, every file the git blob verbatim. No `.gitattributes` export rules or line-ending
  conversion are applied. Submodules are recorded as gitlinks only (Nextcloud `3rdparty`, three in
  nextcloud-mcp-server).
- `SOURCE.json`: commit, git tree id, counts, archive sha256, licence files, and the evidence that ties
  the commit to the build that ran (`meta.identified_by`, `meta.status`).
- `FILES.tsv`: mode, git blob id, size and path of every file.
- `excerpts/`: verbatim copies of the files on the code path we measured, readable on GitHub without
  unpacking (their blob ids are checked against `FILES.tsv`).

## Verify

    python3 upstream_snapshot.py verify .          # every snapshot
    python3 upstream_snapshot.py verify gitea-mcp-1.13.0

`OK … archive == upstream tree <id>` means that hashing the files in the archive the way git does
gives exactly the tree id of the upstream commit. Anyone can compare that id with upstream, for
example with `git ls-remote` plus `git rev-parse <commit>^{tree}` on a clone. A changed byte, a
missing file or a changed file mode makes the check fail.

gitea-mcp goes one step further: `rebuild_gitea_mcp.sh` rebuilds the binary from the archived source
with the repository's own Dockerfile flags. The result has the same sha256 as `/app/gitea-mcp` in the
image digest pinned in `testbed/docker-compose.yml`: `a24df0d1…01a5`, identical on 2026-11-19. Running
the script again repeats that check.

## Re-create or update

    python3 upstream_snapshot.py fetch components.json --root . --work /tmp/upstream-work

This command checks that each tag still resolves upstream to the registered commit, fetches exactly
that commit, rebuilds the archives (they are deterministic, so the sha256 values do not change),
regenerates `INDEX.*` and verifies everything. If vm-c reports a different nextcloud-mcp-server
revision, change its `commit`/`version` in `components.json` and re-run with
`--only nextcloud-mcp-server`.

## Comparing with a later fixed version

Diff upstream from the recorded commit to the fixed one, for example
`git diff 34ba56e9..<fix> -- operation/issue/`. If the upstream history were rewritten, unpack our
archive and diff the directories (`diff -ru`).

## Licences

All six are open source and the licence text is inside each archive: Apache-2.0 (ToolHive,
agentgateway), MIT (Gitea, gitea-mcp), AGPL-3.0 (Nextcloud server, nextcloud-mcp-server). The archives
are unmodified copies kept as research evidence, with the licence notices intact.

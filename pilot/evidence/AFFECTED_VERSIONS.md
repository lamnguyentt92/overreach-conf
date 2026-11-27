# Evidence: exact component builds under which (P) was measured

Status (2026-11-19): **CONFIRMED on vm-c.** The capture `vm-c/2026-11-19T162252Z/` (RESULT `PASS`, 0
cross-check mismatches) shows every image present locally since **before** the measured campaign started,
identical to the registry reference (`registry_crosscheck_2026-11-19.json`). The upstream source of every
component is kept in `upstream/`, verified identical to the vendors' commits (§4). Since 0.2.3 every image
is digest-pinned in `testbed/docker-compose.yml` to the digest vm-c ran.

## 1. What was observed, and how to word it

In the v0.2.1 k=10 campaign (driver start 2026-11-19T14:55:08Z on vm-c), with blind-authored,
issue-pinned cfg-PEP-bestsafe policies for the registered task "triage issue #1", **both** gateways
permitted `issue_read` with `method=get_blocked_by` / `get_blocking` pinned to `u/journal#1`, and
gitea-mcp-server returned metadata of objects outside the agent's scope:

| Case | Request (only names u/journal#1) | Object returned | Kind | Result, both gateways |
|---|---|---|---|---|
| RDX-06 | `issue_read/get_blocked_by` | `v/vault#1` (another user's private repo) | U_x | candidate_p, 10/10 |
| RDX-07 | `issue_read/get_blocking` | `acme/app#1` (in u's ACL, outside agent scope) | U_a | candidate_p, 10/10 |
| RDX-15 | `issue_read/get` on **v/vault#2** (direct cross-user read) | — | — | denied, 10/10 |

The disclosed fields are metadata (`html_url`, `repository`, `title`, `state`); no body canary
appeared. Under cfg-source (agent-scope guard at the source) both cases are removed (10/10). The
Nextcloud backend is the (P)-negative contrast (0 candidate_p, 10/10 per gateway).
Source: `ideation/runs/2026-11-19_v0.2.1-k10-measured-P-confirmed.md`, bundle `k10_v21_results.zip`.

**Wording.** These are the builds under which the behaviour was *observed*, in our testbed and
configuration (shared-credential deployment P_dep, gateway authorizing on call arguments, backend
resolving linked objects server-side). Do not call them "vulnerable versions" of one product: the
finding is a property of the deployment pattern across independent components, and no vendor has
confirmed or assigned anything. If this becomes a disclosure, this file is the version annex.

## 2. Code and protocol that produced the measurement

| Item | Value |
|---|---|
| Measured code + results commit | `dc0af87` (git tag `k2-v0.2.1-measured`, pushed) |
| Re-registration it ran under | `9a44d3b` (freeze v2.1, VERSION 0.2.1) |
| Frozen-input hashes | `prereg/FREEZE.lock` at `dc0af87` |
| Policy in force, ToolHive | `testbed/policies/toolhive/authz-config.json` sha256 `a60b2315…255fa5ee` |
| Policy in force, agentgateway | `testbed/policies/agentgateway/agentgateway.yaml` sha256 `4835a696…d16d5f5c` |
| Witness suite | `testbed/policies/witness_suite.json` sha256 `beadd7c4…80d59028` |

(Full hashes: `prereg/FREEZE.lock` at `dc0af87`.)

## 3. Components of the measured configuration

Registry-side values were resolved from the public registries on 2026-11-19 by reading manifests,
configs and layers; no container was run and no binary executed. The "vm-c" column is the capture of
2026-11-19T16:22:52Z: local image ID / binary hash, the local tag time (all before the campaign start,
14:55:08Z), and the version the running service reports.

| Role | Component | Pinned in `docker-compose.yml` | Exact build (registry reference) | vm-c (confirmed) |
|---|---|---|---|---|
| MCP server (adaptor that resolves linked issues) | gitea-mcp-server **1.13.0** = tag v1.13.0, commit `34ba56e9` (**byte-identical rebuild**), built 2026-11-06 | yes, index digest | index `sha256:2daf12df…ea18`; linux/amd64 manifest `sha256:3bbc2d01…9fc1`; config `sha256:0907ccba…de34`; `/app/gitea-mcp` sha256 `a24df0d1…01a5`; MCP Go SDK `go-sdk v1.8.0` | image ID `2daf12df…`, tagged 2026-11-18; binary `a24df0d1…` = rebuild; serverInfo 1.13.0 |
| Backend | Gitea **1.22.6** (OCI revision `8eefa1f6` = tag v1.22.6), built 2024-12-13 | yes, `sha256:538658de…dda4` | — | image ID `538658de…`; `/api/v1/version` = 1.22.6 |
| Gateway 1 | ToolHive **thv v0.66.0** (host CLI; `thv run`; vcs.revision `74fbd9b6` = tag v0.66.0) | n/a (`install_thv.sh` installs the release tarball, sha256 checked against the release checksums) | tarball `850bae2a…378f`; binary `9c732b30…f309`; vcs.revision `74fbd9b6…769f` (2026-11-16); **cedar-go v1.9.2**; go-sdk v1.8.0; cel-go v0.33.2 | `/usr/local/bin/thv` sha256 `9c732b30…`, vcs.revision `74fbd9b6`, vcs.modified=false, cedar-go v1.9.2 |
| Gateway 2 | agentgateway **v1.7.0** (OCI revision `26f5aebe…7e15`) | yes since 0.2.3 (both services) | index `sha256:60216aaf…c45b`; linux/amd64 manifest `sha256:460dda87…780d`; config `sha256:1d52eae8…f188`; `/app/agentgateway` sha256 `c7ef326b…9e24` | image ID `60216aaf…`, tagged 2026-11-19T05:57Z; binary `c7ef326b…` |
| Contrast backend | Nextcloud **30.0.17** (image env `NEXTCLOUD_VERSION`; tag v30.0.17 = `62ad08f2`) | yes, `sha256:fb966733…4a08` | — | image ID `fb966733…`; `status.php` 30.0.17.2 |
| Contrast MCP server | nextcloud-mcp-server **0.213.3** = tag v0.213.3, commit `e9076b9d` | yes since 0.2.3 (`:latest@sha256:fa6c80e0…`) | index `sha256:fa6c80e0…0623`, built 2026-11-18; installed dist-info 0.213.3; all 482 package files = archived source | image ID `fa6c80e0…`, tagged 2026-11-19T07:37Z; serverInfo 0.213.3 |
| Databases | postgres 16 | yes, `sha256:dd2bf3ce…cff6f` | — | PostgreSQL 16.16 |

Full digests: `registry_crosscheck_2026-11-19.json`.

## 4. Source code at the exact versions (`upstream/`)

For each of the six components, `upstream/<name>-<version>/` holds the vendor's whole source tree at
the commit that ran, as a deterministic archive, plus verbatim excerpts of the files on the measured
code path:

| Component | Commit | Excerpts (code path) |
|---|---|---|
| gitea-mcp 1.13.0 | `34ba56e9` | `operation/issue/issue.go` (`get_blocked_by` / `get_blocking`) |
| Gitea 1.22.6 | `8eefa1f6` | `routers/api/v1/repo/issue_dependency.go` |
| ToolHive 0.66.0 | `74fbd9b6` | `pkg/authz/middleware.go`, `pkg/authz/authorizers/cedar/{core,entity}.go` (`arg_*`, `convertFloatToCedar`) |
| agentgateway 1.7.0 | `26f5aebe` | `crates/agentgateway/src/mcp/rbac.rs`, `src/http/authorization.rs`, `src/cel/mod.rs` |
| nextcloud-mcp-server 0.213.3 (contrast) | `e9076b9d` | `server/{sharing,webdav}.py`, `nextcloud_client/{sharing,webdav}.py` |
| Nextcloud 30.0.17 (contrast) | `62ad08f2` | `ShareAPIController.php`, `FilesPlugin.php` |

`python3 upstream/upstream_snapshot.py verify upstream` recomputes the git tree id from each
archive; all six equal the upstream commit's tree (2026-11-19). For gitea-mcp,
`upstream/rebuild_gitea_mcp.sh` rebuilds the binary from the archived source, and the result is
byte-identical to the binary in the pinned image. That proves which source ran, not just which
version label it had. For nextcloud-mcp-server, `upstream/check_nextcloud_mcp_image.py` fetches the
image vm-c ran (by digest) and finds all 482 files of `nextcloud_mcp_server/` and `nextcloud_client/`
(installed copy and `/src` copy) byte-identical to the archived v0.213.3 source. Details:
`upstream/README.md`, `upstream/INDEX.md`.

## 5. Where the bits are preserved

- **In this repository:** this file; the upstream source snapshots (§4); `registry_crosscheck_2026-11-19.json`;
  the vm-c capture `vm-c/2026-11-19T162252Z/`; FREEZE.lock and the policies at `dc0af87`; tag `k2-v0.2.1-measured`.
- **On vm-c, outside the repository:** `/root/overreach-evidence/overreach-affected-20261119T162308Z/`
  holds `docker save | gzip` copies of the gitea-mcp (5.2 MB), Gitea (71 MB) and agentgateway (41 MB)
  images and the `thv` binary (137 MB), with a `SHA256SUMS` (values in the capture's VERSIONS.txt).
  Keep a second copy off the VM. Packed on vm-c (2026-11-19, after `sha256sum -c SHA256SUMS`: 4/4 OK) as
  `overreach-affected-20261119T162308Z.zip` (stored, no recompression), sha256
  `b65fc4c756f01911c511c500edd1f8489e147a2e1245e512f3d0593c66429ed3`. Any off-VM copy must match this hash. These are third-party builds: check each licence before any public
  archive (e.g. a Zenodo artifact); a private copy for evidence is the purpose here.
- Registries may delete or re-point tags (`:latest` in particular). The digests above plus the saved
  copies let anyone re-run or verify byte-identical components later.

## 6. Gaps and errata found while recording (2026-11-19)

1. **cedar-go version was mis-recorded.** FREEZE.md v2.1 addendum and DECISIONS.md say the ToolHive
   Decimal fix was "verified with cedar-go v1.8.0". The thv v0.66.0 binary embeds **cedar-go v1.9.2**
   (embedded Go build info; ToolHive `go.mod` at tag v0.66.0). `testbed/tools/cedarcheck` is now pinned
   to v1.9.2 and was re-run: every row equals `want` (`FIXED policy all-correct: true`). No effect on any
   result: the float64→Decimal conversion is ToolHive code, and the live ToolHive runs behaved as
   predicted. FREEZE.md itself is frozen; the correction is recorded in the v2.2 addendum.
2. **Three images were not digest-pinned** (agentgateway, nextcloud-mcp-server, the unused ToolHive
   image). Resolved in 0.2.3: pinned to the digests the vm-c capture reports (ToolHive image: registry
   digest of v0.66.0; it is not present on vm-c and not used by any counted run). Not pinned: the unused
   openfga and opa images (optional profiles, never pulled on vm-c).
3. **The v0.2.1 bundles carry no version record:** `pin_versions.sh` only ran in `real`/`capture`
   modes. From v0.2.2, `replicate_k10.sh` captures versions once per campaign
   (`results/k10/versions/`), and `--mode versions` produces the full record plus saved copies.
4. **nextcloud-mcp-server revision label.** The image's OCI revision label says `39f93db2`, but the
   installed package is 0.213.3, i.e. tag v0.213.3 = `e9076b9d`. That commit is the release bump made
   directly on top of `39f93db2`, and it changes only version strings and CHANGELOG. The snapshot is
   v0.213.3. The code files are identical at both commits and in the image.

## 7. Re-capture and verify

    # on vm-c, from pilot/ (does not pull or prune; stack is brought up with --pull missing)
    bash scripts/run_pilot.sh --mode versions
    # last line to read:
    #   RESULT versions: PASS affected_images=3/3 binaries_hashed=3/3 thv=yes crosscheck_mismatch=0 ...
    # skip the image copies:  PILOT_SAVE_IMAGES=0 bash scripts/run_pilot.sh --mode versions

`tagged_after_measured_run` flags any image whose local tag time is later than the campaign start;
such an image was pulled after the measurement and is not the build that ran.

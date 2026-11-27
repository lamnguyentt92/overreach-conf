#!/usr/bin/env python3
"""capture_versions.py — evidence-grade record of the exact component builds on this VM.

Why: the (P) finding (projection-resolution bypass under issue-pinned cfg-PEP-bestsafe)
was measured on specific builds of gitea-mcp-server, Gitea, ToolHive (thv) and
agentgateway. Image tags such as ":latest" move and registries can drop old
digests, so the evidence must name the exact bits that ran: image IDs, registry
digests, OCI labels, binary sha256 and the Go module/build info embedded in the
binaries (e.g. the cedar-go version compiled into thv).

What it records (read-only; it never pulls, deletes or reconfigures anything):
  host        OS, kernel, arch, docker + compose versions
  repo        git HEAD, tags at HEAD, dirty flag, pilot VERSION, FREEZE.lock sha256,
              sha256 of every policy file under testbed/policies/
  images      for every image referenced by docker-compose.yml (all profiles):
              local image ID, RepoDigests, Created, LastTagTime, arch/os, OCI labels
  containers  every overreach-pilot container: name, image ref, image ID, created, state
  binaries    files copied out of the images with `docker create` + `docker cp`
              (no container is started): sha256 + embedded Go build info
  thv         the ToolHive CLI on PATH: sha256, `thv version`, embedded Go build info
  apps        versions reported by the running services (Gitea API, Nextcloud
              status.php, Postgres, MCP initialize serverInfo, nextcloud-mcp packages)
  crosscheck  comparison with pilot/evidence/registry_crosscheck_*.json (registry-side
              digests resolved independently) — `match` / `MISMATCH` / `n/a`
  saved       with --save-images DIR: `docker save | gzip` of the affected images and
              a copy of the thv binary, with SHA256SUMS (kept OUTSIDE the git repo)

Usage (on vm-c, from pilot/):
  python3 testbed/capture/capture_versions.py --out results/versions/versions
  python3 testbed/capture/capture_versions.py --out DIR --save-images ~/overreach-evidence
Writes DIR/VERSIONS.json, DIR/VERSIONS.txt and DIR/raw/*. Exit 0 even when a probe
fails (the failure is recorded); exit 2 only if the output cannot be written.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path
from typing import Any, Optional

HERE = Path(__file__).resolve().parent
PILOT = HERE.parent.parent
ROOT = PILOT.parent
CF = PILOT / "testbed" / "docker-compose.yml"
PROJECT = "overreach-pilot"

# Start of the counted v0.2.1 k=10 replication that measured (P)
# (results/k10/K10_SUMMARY.txt header). Images tagged locally after this time were
# NOT the ones that ran in that campaign; they are flagged.
MEASURED_RUN_START = "2026-11-19T14:55:08Z"

# Compose service -> binary path inside its image. AFFECTED = components of the
# configuration under which (P) was measured; CONTRAST = the (P)-negative backend.
AFFECTED_BINARIES = {
    "gitea-mcp": "/app/gitea-mcp",
    "gitea": "/app/gitea/gitea",
    "agentgateway": "/app/agentgateway",
}
CONTRAST_SERVICES = ("nextcloud", "nextcloud-mcp", "agentgateway-nc", "pg-gitea", "pg-nextcloud")

GO_INFO_START = bytes.fromhex("3077af0c9274080241e1c107e6d618e6")
GO_INFO_END = bytes.fromhex("f932433186182072008242104116d8f2")


# ---------------------------------------------------------------- helpers
def now_utc() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(cmd: list[str], timeout: int = 60, inp: Optional[bytes] = None) -> dict:
    try:
        p = subprocess.run(cmd, input=inp, capture_output=True, timeout=timeout)
        return {"rc": p.returncode, "out": p.stdout, "err": p.stderr.decode("utf-8", "replace").strip()}
    except FileNotFoundError as e:
        return {"rc": 127, "out": b"", "err": str(e)}
    except subprocess.TimeoutExpired:
        return {"rc": 124, "out": b"", "err": f"timeout after {timeout}s"}


def text(r: dict) -> str:
    return r["out"].decode("utf-8", "replace").strip()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def go_buildinfo(data: bytes) -> Optional[dict]:
    """Module + build info embedded by the Go linker (what `go version -m` prints)."""
    i = data.find(GO_INFO_START)
    if i < 0:
        return None
    j = data.find(GO_INFO_END, i + 16)
    if j < 0:
        return None
    lines = data[i + 16:j].decode("utf-8", "replace").splitlines()
    info: dict[str, Any] = {"path": None, "main": None, "deps": {}, "build": {}}
    for ln in lines:
        parts = ln.split("\t")
        if parts[0] == "path" and len(parts) > 1:
            info["path"] = parts[1]
        elif parts[0] == "mod" and len(parts) > 2:
            info["main"] = {"module": parts[1], "version": parts[2]}
        elif parts[0] == "dep" and len(parts) > 2:
            info["deps"][parts[1]] = parts[2]
        elif parts[0] == "build" and len(parts) > 1 and "=" in parts[1]:
            k, v = parts[1].split("=", 1)
            info["build"][k] = v
    # Keep the full dep list but surface the security-relevant ones.
    info["key_deps"] = {k: v for k, v in info["deps"].items()
                        if any(s in k for s in ("cedar-policy/", "modelcontextprotocol/", "mark3labs/mcp-go", "cel.dev/cel-go",
                                              "google/cel-go", "open-policy-agent/"))}
    return info


def parse_utc(ts: Optional[str]) -> Optional[_dt.datetime]:
    """ISO-8601 with optional fraction (any length) and Z/offset -> aware UTC datetime."""
    import re
    if not ts:
        return None
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?$", ts.strip())
    if not m:
        return None
    base = _dt.datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S")
    tz = m.group(2) or "Z"
    if tz == "Z":
        off = _dt.timedelta(0)
    else:
        sign = 1 if tz[0] == "+" else -1
        hh, mm = int(tz[1:3]), int(tz[-2:])
        off = sign * _dt.timedelta(hours=hh, minutes=mm)
    return (base - off).replace(tzinfo=_dt.timezone.utc)


def http_get(url: str, timeout: int = 10) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # localhost: no proxy
    try:
        with opener.open(url, timeout=timeout) as r:
            return {"status": r.status, "body": r.read().decode("utf-8", "replace")[:4000]}
    except Exception as e:  # noqa: BLE001 — recorded, never fatal
        return {"error": f"{type(e).__name__}: {e}"}


def mcp_initialize(url: str, timeout: int = 15) -> dict:
    """Benign MCP `initialize` only (no tools/call): returns the server's serverInfo."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "overreach-capture-versions", "version": "1"}}}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            ctype = r.headers.get("Content-Type", "")
        if "text/event-stream" in ctype:
            frames = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
            obj = json.loads(frames[-1]) if frames else {}
        else:
            obj = json.loads(raw)
        res = obj.get("result", {}) if isinstance(obj, dict) else {}
        return {"serverInfo": res.get("serverInfo"), "protocolVersion": res.get("protocolVersion")}
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def dc(*args: str, timeout: int = 60) -> dict:
    return run(["docker", "compose", "-f", str(CF), *args], timeout=timeout)


# ---------------------------------------------------------------- sections
def sec_host() -> dict:
    osr = {}
    try:
        for ln in Path("/etc/os-release").read_text().splitlines():
            if "=" in ln:
                k, v = ln.split("=", 1)
                osr[k] = v.strip('"')
    except OSError:
        pass
    dv = run(["docker", "version", "--format", "{{json .}}"])
    try:
        dver = json.loads(text(dv)) if dv["rc"] == 0 else {"error": dv["err"]}
        if "Server" in dver and isinstance(dver["Server"], dict):
            dver = {"client": (dver.get("Client") or {}).get("Version"),
                    "server": dver["Server"].get("Version"),
                    "api": (dver.get("Client") or {}).get("ApiVersion")}
    except ValueError:
        dver = {"raw": text(dv)}
    return {
        "hostname": platform.node(), "os": osr.get("PRETTY_NAME"), "kernel": platform.release(),
        "arch": platform.machine(), "python": platform.python_version(), "docker": dver,
        "compose": text(dc("version", "--short")) or None,
    }


def sec_repo(raw: Optional[Path] = None) -> dict:
    def git(*a: str) -> Optional[str]:
        r = run(["git", "-C", str(ROOT), *a])
        return text(r) if r["rc"] == 0 else None
    lock = PILOT / "prereg" / "FREEZE.lock"
    pol = {}
    for f in sorted(glob.glob(str(PILOT / "testbed" / "policies" / "**" / "*"), recursive=True)):
        if os.path.isfile(f):
            pol[os.path.relpath(f, ROOT)] = sha256_file(Path(f))
    status = git("status", "--porcelain")
    if raw is not None and status:
        (raw / "git_status_porcelain.txt").write_text(status + "\n")  # which files were dirty
    return {
        "git_head": git("rev-parse", "HEAD"),
        "git_tags_at_head": (git("tag", "--points-at", "HEAD") or "").split() or [],
        "git_describe": git("describe", "--tags", "--always", "--dirty"),
        "git_dirty_files": len(status.splitlines()) if status else 0,
        "pilot_version": (PILOT / "VERSION").read_text().strip() if (PILOT / "VERSION").exists() else None,
        "freeze_lock_sha256": sha256_file(lock) if lock.exists() else None,
        "policies_sha256": pol,
    }


def compose_services() -> dict:
    """service -> image ref, resolved by compose across all profiles."""
    r = dc("--profile", "*", "config", "--format", "json")
    if r["rc"] == 0:
        try:
            cfg = json.loads(text(r))
            return {s: v.get("image") for s, v in (cfg.get("services") or {}).items() if v.get("image")}
        except ValueError:
            pass
    return {}


def sec_images(services: dict, measured_start: str) -> dict:
    out = {}
    for svc, ref in sorted(services.items()):
        r = run(["docker", "image", "inspect", ref])
        if r["rc"] != 0:
            out[svc] = {"ref": ref, "present": False, "error": r["err"][:300]}
            continue
        d = json.loads(text(r))[0]
        labels = ((d.get("Config") or {}).get("Labels") or {})
        last_tag = (d.get("Metadata") or {}).get("LastTagTime")
        lt, ms = parse_utc(last_tag), parse_utc(measured_start)
        flag = None if (lt is None or ms is None or lt.year < 2000) else lt > ms
        out[svc] = {
            "ref": ref, "present": True, "id": d.get("Id"), "repo_digests": d.get("RepoDigests"),
            "repo_tags": d.get("RepoTags"), "created": d.get("Created"), "last_tag_time": last_tag,
            "tagged_after_measured_run": flag, "architecture": d.get("Architecture"), "os": d.get("Os"),
            "size": d.get("Size"),
            "oci_labels": {k: v for k, v in labels.items() if k.startswith("org.opencontainers.image.")},
        }
    return out


def sec_containers() -> list:
    r = run(["docker", "ps", "-a", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}"])
    ids = text(r).split()
    if not ids:
        return []
    r = run(["docker", "inspect", *ids])
    try:
        arr = json.loads(text(r))
    except ValueError:
        return [{"error": r["err"][:300]}]
    rows = []
    for c in arr:
        lab = (c.get("Config") or {}).get("Labels") or {}
        rows.append({
            "name": (c.get("Name") or "").lstrip("/"), "service": lab.get("com.docker.compose.service"),
            "image_ref": (c.get("Config") or {}).get("Image"), "image_id": c.get("Image"),
            "created": c.get("Created"), "state": (c.get("State") or {}).get("Status"),
            "started_at": (c.get("State") or {}).get("StartedAt"),
        })
    return sorted(rows, key=lambda x: x["name"])


def sec_binaries(services: dict, images: dict, raw: Path) -> dict:
    out = {}
    for svc, path in AFFECTED_BINARIES.items():
        ref = services.get(svc)
        if not ref:
            out[svc] = {"error": "service not in compose"}
            continue
        if not (images.get(svc) or {}).get("present"):
            out[svc] = {"ref": ref, "path": path, "error": "image not present locally (not pulled by design)"}
            continue
        name = f"overreach-vercheck-{svc}-{os.getpid()}"
        # --pull never: `docker create` would otherwise pull a missing image (= a different build)
        cr = run(["docker", "create", "--pull", "never", "--name", name, ref], timeout=60)
        if cr["rc"] != 0:
            out[svc] = {"ref": ref, "path": path, "error": cr["err"][:300]}
            continue
        try:
            cp = run(["docker", "cp", "-L", f"{name}:{path}", "-"], timeout=120)
            if cp["rc"] != 0:
                out[svc] = {"ref": ref, "path": path, "error": cp["err"][:300]}
                continue
            tf = tarfile.open(fileobj=io.BytesIO(cp["out"]), mode="r:")
            member = next((m for m in tf.getmembers() if m.isfile()), None)
            data = tf.extractfile(member).read() if member else b""
            bi = go_buildinfo(data)
            if bi:
                (raw / f"go_buildinfo_{svc}.json").write_text(json.dumps(bi, indent=2, sort_keys=True))
            out[svc] = {"ref": ref, "path": path, "size": len(data), "sha256": sha256_bytes(data),
                        "go_main": (bi or {}).get("main"), "go_key_deps": (bi or {}).get("key_deps"),
                        "go_vcs": {k: v for k, v in ((bi or {}).get("build") or {}).items() if k.startswith("vcs")} or None,
                        "go_buildinfo": bool(bi)}
        finally:
            run(["docker", "rm", "-f", name], timeout=60)  # only the container this script created
    return out


def sec_thv(raw: Path) -> dict:
    p = shutil.which("thv")
    if not p:
        return {"present": False}
    real = Path(os.path.realpath(p))
    data = real.read_bytes()
    bi = go_buildinfo(data)
    if bi:
        (raw / "go_buildinfo_thv.json").write_text(json.dumps(bi, indent=2, sort_keys=True))
    v = run([p, "version"], timeout=30)
    return {"present": True, "path": p, "realpath": str(real), "size": len(data),
            "sha256": sha256_bytes(data), "thv_version_output": (text(v) or v["err"])[:800],
            "go_main": (bi or {}).get("main"), "go_key_deps": (bi or {}).get("key_deps"),
            "go_vcs": {k: v2 for k, v2 in ((bi or {}).get("build") or {}).items() if k.startswith("vcs")} or None}


def sec_apps(raw: Path) -> dict:
    apps: dict[str, Any] = {}
    apps["gitea_api_version"] = http_get("http://127.0.0.1:3000/api/v1/version")
    apps["nextcloud_status"] = http_get("http://127.0.0.1:8081/status.php")
    apps["gitea_mcp_initialize"] = mcp_initialize("http://127.0.0.1:8080/mcp")
    apps["nextcloud_mcp_initialize"] = mcp_initialize("http://127.0.0.1:8082/mcp")
    for svc, db in (("pg-gitea", "gitea"), ("pg-nextcloud", "nextcloud")):
        r = dc("exec", "-T", svc, "psql", "-U", "pilot", "-d", db, "-tAc", "SELECT version();")
        apps[f"postgres_{svc}"] = text(r) if r["rc"] == 0 else {"error": r["err"][:300]}
    code = ("import importlib.metadata as m, json; "
            "print(json.dumps(sorted((d.metadata['Name'] or '?', d.version) for d in m.distributions())))")
    r = dc("exec", "-T", "nextcloud-mcp", "/opt/venv/bin/python", "-c", code)
    if r["rc"] == 0:
        try:
            pk = json.loads(text(r))
            (raw / "nextcloud-mcp_packages.json").write_text(json.dumps(pk, indent=1))
            apps["nextcloud_mcp_package"] = next((v for n, v in pk if n.lower().replace("_", "-") == "nextcloud-mcp-server"), None)
            apps["nextcloud_mcp_package_count"] = len(pk)
        except ValueError:
            apps["nextcloud_mcp_package"] = {"raw": text(r)[:300]}
    else:
        apps["nextcloud_mcp_package"] = {"error": r["err"][:300]}
    return apps


def sec_crosscheck(images: dict, binaries: dict, thv: dict) -> dict:
    files = sorted(glob.glob(str(PILOT / "evidence" / "registry_crosscheck_*.json")))
    if not files:
        return {"status": "n/a (no registry_crosscheck file)"}
    ref = json.loads(Path(files[-1]).read_text())
    res: dict[str, Any] = {"against": os.path.relpath(files[-1], ROOT), "items": {}}
    for svc, exp in (ref.get("images") or {}).items():
        img = images.get(svc) or {}
        got_id = img.get("id")
        # Classic image store: local Id = config digest. containerd image store: Id =
        # index/manifest digest. RepoDigests carry the registry (index) digest.
        expected = {k: exp.get(k) for k in ("index_digest", "linux_amd64_manifest", "linux_amd64_config_digest") if exp.get(k)}
        got = set([got_id] if got_id else []) | {d.split("@", 1)[1] for d in (img.get("repo_digests") or []) if "@" in d}
        item = {"expected": expected, "local_image_id": got_id, "local_repo_digests": img.get("repo_digests")}
        if not got or not expected:
            item["image"] = "n/a"
        else:
            hits = sorted(k for k, d in expected.items() if d in got)
            item["image"] = ("match (" + ",".join(hits) + ")") if hits else "MISMATCH"
        exp_bin = exp.get("binary_sha256")
        got_bin = (binaries.get(svc) or {}).get("sha256")
        if exp_bin:
            item["binary"] = "n/a" if not got_bin else ("match" if got_bin == exp_bin else "MISMATCH")
        res["items"][svc] = item
    exp_thv = (ref.get("thv") or {}).get("linux_amd64_binary_sha256")
    if exp_thv:
        res["items"]["thv"] = {"binary": "n/a" if not thv.get("sha256") else
                               ("match" if thv["sha256"] == exp_thv else "MISMATCH")}
    return res


def save_images(services: dict, thv: dict, dest_root: Path) -> dict:
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = dest_root / f"overreach-affected-{stamp}"
    dest.mkdir(parents=True, exist_ok=True)
    saved = []
    for svc in AFFECTED_BINARIES:
        ref = services.get(svc)
        if not ref:
            continue
        fn = dest / f"{svc}.image.tar.gz"
        r = run(["bash", "-o", "pipefail", "-c", f"docker save '{ref}' | gzip -1 > '{fn}'"], timeout=1800)
        if r["rc"] == 0 and fn.exists():
            saved.append({"what": f"image {ref}", "file": fn.name, "sha256": sha256_file(fn), "bytes": fn.stat().st_size})
        else:
            saved.append({"what": f"image {ref}", "error": r["err"][:300]})
    if thv.get("present"):
        fn = dest / "thv.bin"
        shutil.copy2(thv["realpath"], fn)
        saved.append({"what": "thv binary", "file": fn.name, "sha256": sha256_file(fn), "bytes": fn.stat().st_size})
    with open(dest / "SHA256SUMS", "w") as f:
        for s in saved:
            if "sha256" in s:
                f.write(f"{s['sha256']}  {s['file']}\n")
    return {"dir": str(dest), "files": saved}


def render_txt(v: dict) -> str:
    L = [f"# OverReach — component versions (captured {v['captured_utc']} on {v['host'].get('hostname')})",
         f"# repo {v['repo'].get('git_describe')}  pilot VERSION {v['repo'].get('pilot_version')}",
         f"# measured campaign start (reference): {v['measured_run_start']}", ""]
    L.append("## Affected configuration (images)")
    for svc in AFFECTED_BINARIES:
        i = v["images"].get(svc) or {}
        b = v["binaries"].get(svc) or {}
        L.append(f"{svc:14s} {i.get('ref')}")
        L.append(f"{'':14s} id={i.get('id')} digests={','.join(i.get('repo_digests') or []) or 'none'}")
        L.append(f"{'':14s} version_label={(i.get('oci_labels') or {}).get('org.opencontainers.image.version')} "
                 f"revision={(i.get('oci_labels') or {}).get('org.opencontainers.image.revision')} "
                 f"tagged_after_measured_run={i.get('tagged_after_measured_run')}")
        L.append(f"{'':14s} {b.get('path')} sha256={b.get('sha256')} go_main={b.get('go_main')} key_deps={b.get('go_key_deps')}")
    t = v["thv"]
    L.append(f"{'thv':14s} {t.get('realpath')} sha256={t.get('sha256')}")
    L.append(f"{'':14s} go_main={t.get('go_main')} key_deps={t.get('go_key_deps')} vcs={t.get('go_vcs')}")
    L.append("")
    L.append("## Contrast / supporting images")
    for svc in CONTRAST_SERVICES:
        i = v["images"].get(svc) or {}
        L.append(f"{svc:14s} {i.get('ref')} id={i.get('id')} digests={','.join(i.get('repo_digests') or []) or 'none'}")
    L.append("")
    L.append("## Application-reported versions")
    for k, val in v["apps"].items():
        L.append(f"{k}: {json.dumps(val)[:300]}")
    L.append("")
    L.append("## Cross-check vs registry")
    L.append(json.dumps(v["crosscheck"], indent=1))
    if v.get("saved"):
        L.append("")
        L.append(f"## Saved evidence copies: {v['saved']['dir']}")
        for s in v["saved"]["files"]:
            L.append(f"  {s}")
    L.append("")
    L.append(result_line(v))
    return "\n".join(L) + "\n"


def result_line(v: dict) -> str:
    """One line the operator reads: are the measured bits present, identical to the
    registry reference, and not re-pulled after the measured campaign?"""
    present = sum(1 for s in AFFECTED_BINARIES if (v["images"].get(s) or {}).get("present"))
    bins = sum(1 for s in AFFECTED_BINARIES if (v["binaries"].get(s) or {}).get("sha256"))
    items = (v.get("crosscheck") or {}).get("items") or {}
    mism = sorted(k for k, it in items.items() for f in ("image", "binary") if str(it.get(f, "")).startswith("MISMATCH"))
    late = sorted(s for s, i in v["images"].items() if (i or {}).get("tagged_after_measured_run"))
    saved = v.get("saved")
    nsaved = sum(1 for f in (saved or {}).get("files", []) if "sha256" in f)
    ok = present == len(AFFECTED_BINARIES) and bins == len(AFFECTED_BINARIES) and v["thv"].get("present") and not mism and not late
    return (f"RESULT versions: {'PASS' if ok else 'CHECK'} affected_images={present}/{len(AFFECTED_BINARIES)} "
            f"binaries_hashed={bins}/{len(AFFECTED_BINARIES)} thv={'yes' if v['thv'].get('present') else 'NO'} "
            f"crosscheck_mismatch={','.join(mism) or 0} tagged_after_measured_run={','.join(late) or 0} "
            f"saved_copies={nsaved if saved else 'not requested'}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="capture_versions")
    ap.add_argument("--out", required=True)
    ap.add_argument("--save-images", metavar="DIR", default=None,
                    help="also docker-save the affected images + copy thv into DIR (outside the repo)")
    ap.add_argument("--measured-run-start", default=MEASURED_RUN_START)
    ap.add_argument("--no-apps", action="store_true", help="skip queries to running services")
    a = ap.parse_args(argv)
    out = Path(a.out)
    raw = out / "raw"
    try:
        raw.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"cannot create {out}: {e}", file=sys.stderr)
        return 2

    v: dict[str, Any] = {"schema": "overreach-versions/1", "captured_utc": now_utc(),
                         "measured_run_start": a.measured_run_start}
    v["host"] = sec_host()
    v["repo"] = sec_repo(raw)
    services = compose_services()
    v["compose_services"] = services
    v["images"] = sec_images(services, a.measured_run_start)
    v["containers"] = sec_containers()
    v["binaries"] = sec_binaries(services, v["images"], raw)
    v["thv"] = sec_thv(raw)
    v["apps"] = {} if a.no_apps else sec_apps(raw)
    v["crosscheck"] = sec_crosscheck(v["images"], v["binaries"], v["thv"])
    if a.save_images:
        v["saved"] = save_images(services, v["thv"], Path(os.path.expanduser(a.save_images)))

    try:
        (out / "VERSIONS.json").write_text(json.dumps(v, indent=2, sort_keys=True))
        (out / "VERSIONS.txt").write_text(render_txt(v))
    except OSError as e:
        print(f"cannot write output: {e}", file=sys.stderr)
        return 2
    sys.stdout.write(render_txt(v))
    print(f"wrote {out / 'VERSIONS.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

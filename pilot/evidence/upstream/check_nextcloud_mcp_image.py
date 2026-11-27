#!/usr/bin/env python3
"""check_nextcloud_mcp_image.py — show that the Python code inside the nextcloud-mcp-server
image that ran is exactly the source archived in nextcloud-mcp-server-0.213.3/.

The image is fetched from the registry by the digest vm-c reported (no docker needed, nothing
is run). Every file under nextcloud_mcp_server/ and nextcloud_client/ — both the installed copy
in site-packages and the /src copy — is hashed as a git blob and compared with the archived
tree; the installed dist-info versions are printed (they identify the release, v0.213.3).

Usage: python3 check_nextcloud_mcp_image.py [--manifest sha256:...]
Needs network access to ghcr.io. Exit 0 = every file identical, 1 = any difference.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAP = HERE / "nextcloud-mcp-server-0.213.3"
REPO = "cbcoutinho/nextcloud-mcp-server"
# linux/amd64 manifest of index sha256:fa6c80e0…0623 (the image ID vm-c reported, 2026-11-19)
MANIFEST = "sha256:5c16d05876ede20f161d3296b72e94b6fc0c9072856c8e1045d03669d26b5132"


def curl(args: list[str]) -> bytes:
    return subprocess.run(["curl", "-fsSL", *args], capture_output=True, check=True).stdout


def blob_oid(d: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(d) + d).hexdigest()


def archived_tree() -> dict[str, str]:
    src = json.loads((SNAP / "SOURCE.json").read_text())
    data = b"".join((SNAP / p["file"]).read_bytes() for p in src["archive"]["parts"])
    out = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        pre = src["name"] + "/"
        for m in tf.getmembers():
            if m.isfile():
                out[m.name[len(pre):]] = blob_oid(tf.extractfile(m).read())
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=MANIFEST)
    a = ap.parse_args(argv)
    tok = json.loads(curl([f"https://ghcr.io/token?scope=repository:{REPO}:pull"]))["token"]
    auth = ["-H", f"Authorization: Bearer {tok}"]
    acc = ["-H", "Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"]
    man = json.loads(curl(auth + acc + [f"https://ghcr.io/v2/{REPO}/manifests/{a.manifest}"]))
    img, versions = {}, {}
    for layer in man["layers"]:
        raw = curl(auth + [f"https://ghcr.io/v2/{REPO}/blobs/{layer['digest']}"])
        try:
            tf = tarfile.open(fileobj=io.BytesIO(raw), mode="r:*")
        except tarfile.TarError:
            continue
        for m in tf.getmembers():
            n = m.name
            if not m.isfile() or "__pycache__" in n:
                continue
            if n.endswith(".dist-info/METADATA") and "nextcloud" in n:
                v = [ln for ln in tf.extractfile(m).read().decode().splitlines() if ln.startswith("Version:")]
                versions[n.rsplit("/", 2)[-2]] = v[0].split(":", 1)[1].strip() if v else None
            elif "/nextcloud_mcp_server/" in "/" + n or "/nextcloud_client/" in n:
                img[n] = blob_oid(tf.extractfile(m).read())
    tree = archived_tree()
    same, bad = 0, []
    for n, oid in sorted(img.items()):
        if "site-packages/" in n:
            rel = n.split("site-packages/", 1)[1]
            if rel.startswith("nextcloud_client/"):
                rel = "packages/nextcloud-client/src/" + rel
        else:
            rel = n[len("src/"):] if n.startswith("src/") else n
        if tree.get(rel) == oid:
            same += 1
        else:
            bad.append((n, "not in archive" if rel not in tree else "DIFFERENT"))
    print(f"image manifest {a.manifest}")
    print(f"installed versions: {versions}")
    print(f"files compared: {len(img)}  identical: {same}  different/missing: {len(bad)}")
    for n, why in bad[:20]:
        print(f"  {why}: {n}")
    ok = img and not bad
    print("RESULT image-source:", "IDENTICAL to archived v0.213.3 source" if ok else "DIFFERENCES FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

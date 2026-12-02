"""Shared helpers of test_d7.py and test_d5.py: module loading, a throw-away checkout shape around the REAL
item files (fake NDSS secrets, stand-in `docker`, `curl`, `pgrep`), and a counted-tree builder. No Docker."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WPD = REPO / "journal" / "wpd"
VOCAB = {"correct_permit", "correct_deny", "over_restrictive", "permit_no_effect", "ordinary_bola_s",
         "candidate_p[U_x]", "candidate_p[U_a]", "candidate_p[U_x+U_a]", "permit_backend_refused",
         "permit_backend_error", "permit_effect_unobserved", "unexpected", "rejected_invalid"}
NDSS_SERVICES = ("gitlab", "pg-gitlab", "gitlab-mcp", "gitlab-mcp-u", "agentgateway-gl", "sanitizer-egress-gl",
                 "sanitizer-src-gl", "agentgateway-src-gl", "agentgateway-u-gl", "paware-gl")
SECRETS = (b"STUBSECRET", b"FAKEFAKE", b"fakebearer", b"stubbearerstubbearer", b"FAKEORACLE", b"STUBMINTED", b"FAKEUSERTOKEN")


def load_item(key: str):
    name = f"run_{key}"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, WPD / key / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def run(cmd, env=None, cwd=None, timeout=600):
    return subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=cwd, timeout=timeout)


DOCKER_STUB = r"""#!/usr/bin/env bash
echo "$*" >> "${DOCKER_STUB_LOG}"
case "$1" in
  inspect)
    if [ "$2" = "-f" ]; then case "$3" in *Running*) echo true ;; *) echo "sha256:stubimage" ;; esac
    else echo '[{"Name":"/'"$2"'","Image":"sha256:stubimage","Config":{"Image":"example/image@sha256:stub","Cmd":["-f","/etc/agentgateway/agentgateway.yaml"],"Env":["GITLAB_PERSONAL_ACCESS_TOKEN=glpat-STUBSECRETSTUBSECRET00","STREAMABLE_HTTP_AUTH_TOKEN=stubbearerstubbearer","GITLAB_TOOLSETS=core,issues"]},"Mounts":[{"Source":"/x/policy","Destination":"/etc/agentgateway","RW":false}]}]'; fi ;;
  image) echo '["example/image@sha256:stub"]' ;;
  logs) echo "stub server log Bearer stubbearerstubbearer" ;;
  network) : ;;
  compose) case " $* " in *" exec "*) cat >/dev/null ;; esac ;;   # like `compose exec -T`: reads its stdin
  *) echo "unexpected docker call: $*" >&2; exit 97 ;;
esac
"""
CURL_STUB = r"""#!/usr/bin/env bash
echo "$*" >> "${CURL_STUB_LOG}"
case " $* " in
  *"/debug/trace"*) echo 'data: {"requestId": null, "message": {"type": "stub trace opened"}}'; exec sleep 600 ;;
  *) exit 0 ;;
esac
"""


def make_fake_repo(tmp_path, items=("d7", "d5")):
    """root, env, docker log, curl log. The driver's testbed path runs without Docker and without touching the
    real pilot/ tree or the real results folders."""
    root = tmp_path / "repo"
    (root / "journal" / "scripts").mkdir(parents=True)
    (root / "journal" / "wpd").mkdir()
    for f in ("wpd_d7_run.sh", "wpd_d5_run.sh", "wpd_d4_run.sh"):
        shutil.copy(REPO / "journal" / "scripts" / f, root / "journal" / "scripts" / f)
    for d in ("d4", "d5", "d7", "tests"):
        (root / "journal" / "wpd" / d).symlink_to(WPD / d)
    # a private copy of journal/prereg WITHOUT the D7 and D5 manifests: the driver tests see the state before the
    # freeze (the real folder is never written; since the freeze of 2026-11-30 it holds both manifests)
    (root / "journal" / "prereg").mkdir()
    for f in (REPO / "journal" / "prereg").iterdir():
        if f.is_file() and f.name not in ("WPD_D7_FREEZE.sha256", "WPD_D5_FREEZE.sha256"):
            shutil.copy(f, root / "journal" / "prereg" / f.name)
    (root / "journal" / "VERSION").write_text("test\n")
    (root / "pilot" / "secrets").mkdir(parents=True)
    for n in sorted(f.name for f in (REPO / "pilot").iterdir()):       # the whole NDSS tree, read-only by symlink,
        if n not in ("secrets", ".env", "results", ".pytest_cache"):   # except secrets and results
            (root / "pilot" / n).symlink_to(REPO / "pilot" / n)
    (root / "ideation").symlink_to(REPO / "ideation")
    (root / "pilot" / "secrets" / "tokens.env").write_text(
        "GITLAB_TOKEN_SHARED=glpat-FAKEFAKEFAKEFAKEFAKE1\nGITLAB_MCP_AUTH_TOKEN=fakebearerAAAAAAAA\n"
        "GITLAB_MCP_U_AUTH_TOKEN=fakebearerBBBBBBBB\nGITLAB_ORACLE_TOKEN=glpat-FAKEORACLEFAKEORACLE\n"
        "GITLAB_TOKEN_U=glpat-FAKEUSERTOKENFAKEUSER\n")
    (root / "pilot" / "secrets" / "gl_mcp_bearer").write_text("fakebearerAAAAAAAA")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in (("docker", DOCKER_STUB), ("curl", CURL_STUB), ("pgrep", "#!/bin/sh\nexit 1\n")):
        (bindir / name).write_text(body)
        (bindir / name).chmod(0o755)
    dlog, clog = tmp_path / "docker.log", tmp_path / "curl.log"
    dlog.write_text("")
    clog.write_text("")
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}", DOCKER_STUB_LOG=str(dlog), CURL_STUB_LOG=str(clog),
               WPD_RUNNER=str(HERE / "wpd_stub_runner.py"), TMPDIR=str(tmp_path))
    for k in ("D7_RESULTS_ROOT", "D5_RESULTS_ROOT", "WPD_GL_NETWORK", "WPD_CONFIG_CHECK", "WPD_BUDGET_MIN"):
        env.pop(k, None)
    return root, env, dlog, clog


def driver(root, env, item, *args):
    return run(["bash", str(root / "journal" / "scripts" / f"wpd_{item}_run.sh"), *args], env=env, cwd=str(root))


def counted_tree(mod, src_root, dst, spec, k, edit=None):
    """A complete 'counted real_system' campaign tree made from simulation records (labels only matter)."""
    for config in mod.eng.config_names(spec):
        j = json.loads((src_root / config / "run1" / "run.json").read_text())
        j.update(mode="counted", counted=True, evaluation_type="real_system")
        for i in range(1, k + 1):
            jj = json.loads(json.dumps(j))
            jj["run_index"] = str(i)
            if edit:
                edit(config, i, jj)
            d = dst / config / f"run{i}"
            d.mkdir(parents=True)
            (d / "run.json").write_text(json.dumps(jj))


def set_verdict(j, cid, verdict, p_path=None):
    for c in j["cases"]:
        if c["id"] == cid:
            c["verdict"], c["p_path"] = verdict, p_path
            c["wpd"]["verdict_label"] = verdict + (f"[{p_path}]" if p_path else "")

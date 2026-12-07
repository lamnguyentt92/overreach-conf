"""TEST DOUBLE of run_d8.py for the D8 driver test (never a measurement):
    python3 wpd_stub_runner_d8.py d8 <subcommand> ...
As wpd_stub_runner_d7b.py: the frozen shared test double (wpd_stub_runner.py) serves every subcommand except the item
session, which it emulates only for item d7; here the D8 session is emulated the same way (a stub token written into
the session directory, a principal record, `RESULT d8-session...` lines). Nothing else differs."""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import wpd_stub_runner as S  # noqa: E402


def main(argv) -> int:
    if argv[:1] != ["d8"]:
        print("wpd_stub_runner_d8.py serves item d8 only")
        return 64
    cmd = argv[1] if len(argv) > 1 else ""
    opt = (lambda n: argv[argv.index(n) + 1] if n in argv else "")
    if cmd == "session-start":
        mod = S.load("d8")
        spec = mod.eng.load_spec(mod.ITEM)
        sd, pdir = Path(os.environ["WPD_SECRET_DIR"]), Path(opt("--out")) / "principal"
        pdir.mkdir(parents=True, exist_ok=True)
        rec = {"schema": "overreach-journal-d7-principal/1", "session": "stub", "principals": {}, "revoked": False}
        for i, key in enumerate(spec["principals"]):
            (sd / f"pat_{key}").write_text(S.STUB_TOKEN.format(i))
            rec["principals"][key] = {"key": key, "role": spec["principals"][key]["role"], "token_id": 100 + i,
                                      "bot_username": mod.d7.SIM_BOTS[key], "scopes": ["api"], "simulated": True}
        (pdir / "current.json").write_text(json.dumps(rec))
        print(f"RESULT d8-session: OK minted {len(rec['principals'])} project access token(s) (stub; values not shown)")
        return 0
    if cmd == "session-end":
        cur = Path(opt("--out")) / "principal" / "current.json"
        if not cur.is_file():
            print("RESULT d8-session-end: OK nothing was minted in this session")
            return 0
        for f in Path(os.environ["WPD_SECRET_DIR"]).glob("pat_*"):
            f.unlink()
        cur.rename(cur.parent / "session-stub.json")
        print("RESULT d8-session-end: OK every minted token is revoked (stub)")
        return 0
    return S.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

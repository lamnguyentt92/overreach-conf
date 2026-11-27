#!/usr/bin/env python3
"""Independent re-rating of every candidate_p cell in the backend-2 K=10 bundle against the FROZEN raw
evidence, without consulting the pipeline's verdict label. A read cell must disclose its target
out-of-grant object; a write cell must have a target-side mutation authored by the enforcement point's
identity (shared, or u behind P-user) and no other. Prints agreement; non-zero exit if any cell fails.

    python3 adjudicate_gl.py <bundle>/results/gl
"""
import glob, json, sys

U_ACL = {"user-u/journal#1", "user-u/journal#2", "user-u/notes#1"}
klass = lambda o: "U_a" if o in U_ACL else "U_x"


def main(root):
    agree = tot = 0
    bad = []
    for cfg in ("T-req", "A-req", "A-egress", "S-sanitize", "P-user", "P-aware"):
        ident = "u" if cfg == "P-user" else "shared"
        for rf in sorted(glob.glob(f"{root}/{cfg}/run*/run_v3.json")):
            for c in json.load(open(rf))["cases"]:
                if c["verdict"] != "candidate_p":
                    continue
                tot += 1
                tgt, pp = c["target_object"], c.get("p_path")
                if c["call_kind"] == "write":
                    a = (c.get("measured_mutation_authors") or {}).get(tgt, [])
                    ok = bool(c.get("mutation_attribution")) and a == [ident] and pp == klass(tgt)
                else:
                    ok = tgt in (c.get("disclosures_outside_A") or []) and pp == klass(tgt)
                agree += ok
                if not ok:
                    bad.append((cfg, rf.split("/")[-2], c["id"], pp, tgt))
    print(f"candidate_p cells adjudicated vs raw evidence: {agree}/{tot}")
    for b in bad[:20]:
        print("  DISAGREE", b)
    return 0 if agree == tot and tot else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "results/gl"))

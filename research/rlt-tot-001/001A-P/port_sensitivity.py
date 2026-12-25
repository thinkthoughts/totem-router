#!/usr/bin/env python3
"""P07: plants defects in the port and checks that the pull request's own tests notice.

  python3 -I port_sensitivity.py --port CHECKOUT [--out port_sensitivity.json]

001A's sensitivity result belongs to 001A's code, so this is a separate measurement of eval/test_verify_reference.py. Each
defect names the test class or method that should fail; a defect counts as detected only if that test is among the failures.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

V, E = "eval/verify_reference.py", "totem_router/encoding.py"
J, COV, GF, RF, PR, SC, NU, RT, RL = ("test_json", "test_coverage", "test_gate_fields", "test_reference_fields", "test_pairs", "test_scoring",
                                      "NullContext", "MatchesTheRouter", "Release")
DEFECTS = [
    ("byte pin ignored", V, 'if sha256[name] != RELEASE_SHA256[name]:', 'if False:', RL),
    ("integrity failure exits 0", V, 'code, status = 3, "REFUSED', 'code, status = 0, "REFUSED', RL),
    ("unexpected counts pass", V, 'elif release and results != EXPECTED:', 'elif False:', RL),
    ("fixture reported as release", V, '"mode": "release" if release else "fixture"', '"mode": "release"', RL),
    ("fixture claims released bytes", V, 'if release else "not checked"', 'if release else "match"', RL),
    ("release needs the working directory", V, 'os.path.join(HERE, name) for name', 'name for name', RL),
    ("imports torch", V, '    ap = argparse', '    import torch; ap = argparse', RL),
    ("counts printed for refused evidence", V, 'results = None if problems else score(gate, ref)', 'results = score(gate, ref) if gate.keys() <= ref.keys() else None', "InvalidEvidence|Release"),
    ("repeated members accepted", V, 'if len(out) != len(pairs):', 'if False:', J),
    ("NaN and overflow accepted", V, 'if not math.isfinite(float(token)):', 'if False:', J),
    ("deep nesting accepted", V, 'if not shallow(row):', 'if False:', J),
    ("bad UTF-8 replaced", V, 'line.decode("utf-8")', 'line.decode("utf-8", "replace")', J),
    ("blank lines skipped", V, '        try:\n            row = parse(line)', '        if not line: continue\n        try:\n            row = parse(line)', J),
    ("empty files accepted", V, 'if not lines:', 'if False:', J),
    ("repeated keys accepted", V, 'elif key in rows:', 'elif False:', COV),
    ("missing scores accepted", V, 'if key not in ref and ref_complete:', 'if False:', COV),
    ("extra scores accepted", V, 'if key not in gate and gate_complete:', 'if False:', COV),
    ("incomplete pairs accepted", V, 'if mate not in gate and gate_complete:', 'if False:', COV),
    ("kind unchecked", V, 'if row.get("kind") not in KINDS:', 'if False:', GF),
    ("blank task accepted", V, 'or not row["task"].strip():', 'or not row["task"]:', GF),
    ("65 candidates accepted", V, 'MAX_CANDIDATES = 64', 'MAX_CANDIDATES = 65', GF),
    ("context type unchecked", V, 'and isinstance(c.get("sharedContext"), (str, type(None)))', '', GF),
    ("repeated ids accepted", V, 'if len(set(ids)) != len(ids):', 'if False:', GF),
    ('id "NONE" accepted', V, 'RESERVED_IDS = (NONE, "?")', 'RESERVED_IDS = ("?",)', GF),
    ('id "?" accepted', V, 'RESERVED_IDS = (NONE, "?")', 'RESERVED_IDS = (NONE,)', GF),
    ("empty ok accepted", V, 'not strings(ok) or not ok or', 'not strings(ok) or', GF),
    ("repeated ok accepted", V, 'or len(set(ok)) != len(ok)', '', GF),
    ("ok outside the roster accepted", V, 'and not set(ok) <= set(ids) - {NONE}', 'and False', GF),
    ("NONE beside an id accepted", V, 'set(ids) - {NONE}', 'set(ids) | {NONE}', GF),
    ("order compared as a set", V, 'sorted(order) != sorted(ids)', 'set(order) != set(ids)', RF),
    ("canonical order unchecked", V, 'elif order != ids:', 'elif False:', RF),
    ("score count unchecked", V, 'or len(scores) != 1 + len(ids):', ':', RF),
    ("boolean scores accepted", V, 'and not isinstance(value, bool)', '', RF),
    ("pair fields unchecked", V, 'if rest[0] != rest[1]:', 'if False:', PR),
    ("pair answers unchecked", V, 'if set(fwd["ok"]) != set(rev["ok"]):', 'if False:', PR),
    ("pair candidates unchecked", V, 'if sorted(a) != sorted(b):', 'if False:', PR),
    ("reversal unchecked", V, 'elif a != b[::-1]:', 'elif False:', PR),
    ("equal scores select", V, 'if scores[best] > scores[0]', 'if scores[best] >= scores[0]', SC),
    ("last wins ties", V, 'max(range(1, len(scores)),', 'max(range(len(scores) - 1, 0, -1),', SC),
    ("wrong and missed swapped", V, 'if choice[key] == NONE]', 'if choice[key] != NONE ]', SC),
    ("flips uncounted", V, 'sum(choice[f] != choice[r] for f, r in pairs)', '0', SC),
    ("score differences uncounted", V, 'sum(ref[f]["scores"] != ref[r]["scores"] for f, r in pairs)', '0', SC),
    ("null sorts as text", V, 'sorted(c["capabilities"]), c.get("sharedContext") or ""', 'sorted(c["capabilities"]), str(c.get("sharedContext", ""))', NU),
    ("pair contexts normalized", V, '[text(c) for c in row["candidates"]]', '[text({**c, "sharedContext": c.get("sharedContext") or ""}) for c in row["candidates"]]', NU),
    ("capabilities unsorted", V, 'sorted(c["capabilities"])', 'c["capabilities"]', RT),
    ("name left out of the sort", V, 'or "", c["name"], c["id"]))', 'or "", c["id"]))', RT),
    ("distinct inputs ignore the task", V, 'text([row["kind"], row["task"], ', 'text([row["kind"], "t", ', RT),
    ("router drift: sort", E, 'cands[i]["name"], cands[i]["id"]))', 'cands[i]["id"], cands[i]["name"]))', RT),
    ("router drift: abstention", E, 'scores[best] - scores[0] <= margin', 'scores[best] - scores[0] < margin', RT),
    ("router drift: null context", E, 'return ""\n', 'return "none"\n', RT),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    records = []
    with tempfile.TemporaryDirectory(prefix="rlt-tot-001a-p-defect-") as folder:
        for number, (name, file, old, new, wanted) in enumerate([("no defect", V, "", "", "")] + DEFECTS):
            root = os.path.join(folder, str(number))
            for part in ("eval", "totem_router"):
                shutil.copytree(os.path.join(args.port, part), os.path.join(root, part), ignore=shutil.ignore_patterns("__pycache__"))
            path = os.path.join(root, file)
            with open(path, encoding="utf-8") as handle:
                source = handle.read()
            if old and source.count(old) != 1:
                sys.exit(f"defect does not apply to exactly one place: {name}")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(source.replace(old, new) if old else source)
            done = subprocess.run([sys.executable, "-I", os.path.join(root, "eval", "test_verify_reference.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if not old:
                if done.returncode:
                    sys.exit("the tests fail without any defect")
                continue
            failed = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+) \(__main__\.(\w+)", done.stderr.decode(), re.M)))
            names = {part for pair in failed for part in pair}
            hit = done.returncode != 0 and bool(names & set(wanted.split("|")))
            records.append({"defect": name, "file": file, "expected": wanted, "failedTests": sorted({f"{c}.{t}" for t, c in failed}), "detected": hit})
            if not hit:
                print(f"NOT DETECTED: {name}: expected {wanted}, failed {sorted(names)}; {done.stderr.decode()[-200:] if not failed else ''}")
    if args.out:
        with open(args.out, "w") as handle:
            handle.write(json.dumps({"schema": "rlt-tot-001a-p/sensitivity/1", "defects": records}, indent=1, sort_keys=True) + "\n")
    print(f"{sum(r['detected'] for r in records)}/{len(records)} planted defects detected by the pull request's tests")
    return 0 if all(r["detected"] for r in records) else 1


if __name__ == "__main__":
    sys.exit(main())

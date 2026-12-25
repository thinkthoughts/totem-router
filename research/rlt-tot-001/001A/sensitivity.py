#!/usr/bin/env python3
"""Shows that the controls can fail: plants one defect at a time in a temporary copy of the verifier.

  python3 -I sensitivity.py --repo REPO [--out sensitivity.json]

Each defect names the controls that should notice it. A defect counts as detected only if every named control fails.
Exit status 0 means all defects were detected.
"""
import argparse
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# (defect, text in the verifier, replacement, controls that must fail)
DEFECTS = [
    ("missing reference rows ignored", 'if key not in ref:', 'if False:', "N01"),
    ("repeated keys ignored", 'elif key in index:', 'elif False:', "N02 N04"),
    ("unknown reference keys ignored", 'if key not in gate:', 'if False:', "N03"),
    ("missing mates ignored", 'if len(present) < 2:\n            if gate_complete', 'if len(present) < 2:\n            if False and gate_complete', "N05"),
    ("pair members not compared", '    if differing:', '    if False:', "N06"),
    ("pair answers not compared", 'if set(fwd["ok"]) != set(rev["ok"]):', 'if False:', "N06"),
    ("pair candidates not compared", 'if not same(*by_id):', 'if False:', "N07"),
    ("reversal not checked", '[a["id"] for a in fwd["candidates"]][::-1]:', '[a["id"] for a in rev["candidates"]]:', "N07"),
    ("repeated candidate IDs allowed", 'if len(set(ids)) != len(ids):', 'if False:', "N08"),
    ("answers outside the roster allowed", 'elif not set(answer) <= set(ids):', 'elif False:', "N09"),
    ("empty answers allowed", 'if not is_text_list(answer) or not answer:', 'if not is_text_list(answer):', "N10"),
    ("NONE mixing allowed", 'if len(answer) > 1:', 'if False:', "N10"),
    ("reserved IDs allowed", 'if any(i in RESERVED_IDS for i in ids):', 'if False:', "N11"),
    ("? not reserved", 'RESERVED_IDS = (NONE, ABSTAIN)', 'RESERVED_IDS = (NONE,)', "N11"),
    ("order compared as a set", 'elif sorted(order) != sorted(ids):', 'elif set(order) != set(ids):', "N12"),
    ("canonical order not checked", 'elif order != canonical_ids(roster):', 'elif False:', "N13"),
    ("score count not checked", 'if not isinstance(scores, list) or len(scores) != 1 + len(ids):', 'if not isinstance(scores, list):', "N14"),
    ("booleans count as scores", 'if isinstance(value, bool) or not', 'if not', "N15"),
    ("NaN and Infinity accepted", 'raise Refused("NUMBER_NOT_FINITE", "non-JSON number " + token)', 'return 0.0', "N15"),
    ("overflowing numbers accepted", 'if not math.isfinite(value):', 'if False:', "N15"),
    ("repeated members accepted", 'if name in out:', 'if False:', "N16"),
    ("non-object rows skipped", 'raise Refused("JSON_NOT_OBJECT", "line is not a JSON object")', 'return {"key": "V000/fwd"}', "N16"),
    ("65 candidates accepted", 'MAX_CANDIDATES = 64', 'MAX_CANDIDATES = 65', "N17"),
    ("kind not checked", 'if row.get("kind") not in KINDS:', 'if False:', "N17"),
    ("blank task accepted", 'or not row["task"].strip():', 'or not row["task"]:', "N17"),
    ("sharedContext type not checked", '"sharedContext" not in agent or is_text(agent["sharedContext"])', 'True', "N17"),
    ("input bytes not pinned", 'if blob_id(data) != INVENTORY[path] or hashlib.sha256(data).hexdigest() != DEVELOPER_SHA256[path]:', 'if False:', "N18"),
    ("integrity failure exits 0", 'EXIT_INTEGRITY, EXIT_STRUCTURE, EXIT_BASELINE = 0, 2, 3, 4, 5', 'EXIT_INTEGRITY, EXIT_STRUCTURE, EXIT_BASELINE = 0, 2, 0, 4, 5', "N18"),
    ("always abstains", 'return best if scores[best] > scores[0] else 0', 'return 0', "P01 P03 P04 P05 P07"),
    ("selects at equal logits", 'return best if scores[best] > scores[0] else 0', 'return best if scores[best] >= scores[0] else 0', "P02"),
    ("last maximum wins ties", 'if scores[position] > scores[best]:', 'if scores[position] >= scores[best]:', "P03"),
    ("canonical sort ignores context", 'agent.get("sharedContext", ""), agent["name"]', 'agent["name"]', "P04"),
    ("canonical sort uses listed capabilities", 'sorted(agent["capabilities"]), agent.get', 'agent["capabilities"], agent.get', "P04"),
    ("roster order decides", 'choice = entry["order"][position - 1]', 'choice = [a["id"] for a in row["candidates"]][position - 1]', "P04"),
    ("wrong selections counted as missed", 'return "missed" if choice == NONE else "wrong"', 'return "missed"', "P05"),
    ("missed selections counted as wrong", 'return "missed" if choice == NONE else "wrong"', 'return "wrong"', "P06"),
    ("flips never counted", 'flips = [b for b in bases if ', 'flips = [b for b in bases if False and ', "P07"),
    ("baseline comparison always matches", '"MISMATCH" if differences else "MATCH"', '"MATCH"', "P05 P06 P07"),
    ("report depends on the working directory", '"inference": "UNSUPPORTED",', '"inference": "UNSUPPORTED", "cwd": os.getcwd(),', "P08"),
    ("fixture mode claims authenticity", 'semantic["releaseAuthenticity"] = "NOT_CLAIMED"', 'semantic["releaseAuthenticity"] = "INPUT_BYTES_MATCH_FROZEN_RELEASE"', "P01 X01"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("controls", os.path.join(HERE, "controls.py"))
    controls = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(controls)
    with open(os.path.join(HERE, "verify_router_evidence.py")) as handle:
        original = handle.read()

    records = []
    with tempfile.TemporaryDirectory(prefix="rlt-tot-001a-defect-") as folder:
        for number, (name, text, replacement, expected) in enumerate(DEFECTS, 1):
            if original.count(text) != 1:
                sys.exit(f"defect {number} ({name}) no longer applies to exactly one place")
            path = os.path.join(folder, f"defect_{number}.py")
            with open(path, "w") as handle:
                handle.write(original.replace(text, replacement))
            wanted = expected.split()
            report = controls.run_controls(args.repo, path, wanted)
            failed = sorted(c for c, e in report["controls"].items() if e["result"] == "FAIL")
            records.append({"defect": name, "expectedToFail": wanted, "failed": failed, "detected": failed == sorted(wanted)})
            if failed != sorted(wanted):
                print(f"NOT DETECTED: {name}: expected {wanted}, failed {failed}")
    covered = sorted({c for r in records if r["detected"] for c in r["failed"]})
    uncovered = [c for c in controls.REGISTERED if c not in covered]
    report = {"schema": "rlt-tot-001a/sensitivity/1", "defects": records, "controlsShownAbleToFail": covered,
              "registeredControlsNotShown": uncovered}
    if args.out:
        with open(args.out, "w") as handle:
            handle.write(json.dumps(report, sort_keys=True, indent=1) + "\n")
    detected = sum(r["detected"] for r in records)
    print(f"{detected}/{len(records)} planted defects detected; registered controls never shown to fail: {uncovered}")
    return 0 if detected == len(records) and not uncovered else 1


if __name__ == "__main__":
    sys.exit(main())

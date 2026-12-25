#!/usr/bin/env python3
"""P07: runs the accepted 001A controls and the 11 reviewer challenges against the upstream port.

  python3 -I port_controls.py --port CHECKOUT [--out port_controls.json]

CHECKOUT is a checkout of the port candidate. The 001A negative mutations and the reviewer's fixtures and scorer are
imported unchanged from ../001A. A negative control passes only on exit 4 with the exact expected set of reason codes.
Every expectation that differs from 001A is listed in CHANGED with its rationale. The port has no path option in release
mode, so altered release input is presented in a copied eval/ folder.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ACCEPTED = os.path.join(HERE, "..", "001A")
NAMES = ("gate.jsonl", "reference_scores.jsonl")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


C = load("controls", os.path.join(ACCEPTED, "controls.py"))
R = load("reviewer_bc", os.path.join(ACCEPTED, "reviewer_bc.py"))

# (control, 001A subcase): (codes expected from the port, rationale)
CHANGED = {
    ("N17", "candidate sharedContext = null"): (
        ["PAIR_CANDIDATE"], "Null is now a valid type, as in upstream PR #2 (E01 shows acceptance, E02 wrong types). This mutation sets it on a "
        "different agent in each direction, so it is refused as a pair mismatch."),
    ("N15", "score " + "9" * 12): (
        ["REF_SCORE_VALUE"], "A 401-digit integer is still refused, now by the score check instead of the number parser."),
    ("N02", "*"): (["REFERENCE_KEY_DUPLICATE"], "Reason code renamed; same refusal."),
}


class Port:
    def __init__(self, checkout, workdir):
        self.eval, self.workdir, self.count = os.path.join(checkout, "eval"), workdir, 0
        self.gate, self.ref = (open(os.path.join(self.eval, n), "rb").read() for n in NAMES)
        self.module = load("verify_reference", os.path.join(self.eval, "verify_reference.py"))

    def run(self, gate, ref, release=False, env=None):
        self.count += 1
        folder = os.path.join(self.workdir, str(self.count))
        os.mkdir(folder)
        script = shutil.copy(os.path.join(self.eval, "verify_reference.py"), folder)
        paths = [os.path.join(folder, n) for n in NAMES]
        for path, data in zip(paths, (gate, ref)):
            with open(path, "wb") as handle:
                handle.write(data)
        done = subprocess.run([sys.executable, "-I", script] + ([] if release else ["--fixture", *paths]),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=folder)
        try:
            report = json.loads(done.stdout)
        except ValueError:
            report = {"unreadable": done.stderr.decode(errors="replace")[-300:]}
        return done.returncode, report, done.stdout

    def choices(self, ref):
        return [self.module.choose(r["scores"], r["order"]) for r in map(json.loads, ref.splitlines())]


def counts(report):
    return [(report.get("results") or {}).get(k) for k in ("correct", "wrong", "missed", "flips")]


def seen(code, report):
    return {"exit": code, "codes": sorted(report.get("problemCounts", {})), "releasedBytes": report.get("releasedBytes"),
            "countsReported": report.get("results") is not None}


def negatives(port):
    used = set()
    for control, name, codes, change in C.negatives():
        pair = C.Pair(port.gate, port.ref)
        change(pair)
        code, report, _ = port.run(*pair.bytes())
        note = None
        for key in ((control, name), (control, "*")):
            # Both huge-integer subcases share the prefix 999999999999; only the 401-digit one was NUMBER_NOT_FINITE.
            if key in CHANGED and not (control == "N15" and codes == ["REF_SCORE_VALUE"]):
                codes, note = CHANGED[key]
                used.add(key)
        expected = {"exit": 4 if codes else 0, "codes": sorted(codes), "releasedBytes": "not checked", "countsReported": not codes}
        yield control, name, expected, seen(code, report), note
    if used != set(CHANGED):
        raise SystemExit(f"unused expectation changes: {set(CHANGED) - used}")


def integrity(port):
    fwd = C.FWD

    def line(old, new):
        return lambda p: p.ref.__setitem__(fwd, p.ref[fwd].replace(old, new))
    for name, change, file in (
            ("score changed, decision unchanged", line(b"25.375", b"25.5"), "reference"),
            ("timing field changed", line(b'"tokens": 224', b'"tokens": 225'), "reference"),
            ("reference rows reordered", lambda p: p.ref.reverse(), "reference"),
            ("one space added to the gate", lambda p: p.gate.__setitem__(fwd, p.gate[fwd] + b" "), "gate")):
        pair = C.Pair(port.gate, port.ref)
        change(pair)
        code, report, _ = port.run(*pair.bytes(), release=True)
        yield ("N18", name, {"exit": 3, "codes": ["INPUT_NOT_PINNED"], "releasedBytes": "mismatch", "countsReported": False,
                             "structure": "valid", "file": [file]},
               {**seen(code, report), "structure": report.get("structure"), "file": [p["file"] for p in report.get("problems", [])]}, None)


def positives(port):
    solo = [{"id": "a", "name": "A", "capabilities": ["one"]}]
    clash = [{"id": i, "name": n, "capabilities": c, **({"sharedContext": s} if s is not None else {})} for i, n, c, s in (
        ("p", "N", ["z", "a"], None), ("q", "N", ["a", "z"], "ctx"), ("r", "M", ["a", "z"], "ctx"), ("o", "N", ["a", "z"], ""))]
    small = C.small
    for control, name, evidence, choices, expected in (
            ("P01", "single candidate above abstention", small([1.0, 1.5], ["a"], agents=solo), ["a", "a"], [2, 0, 0, 0]),
            ("P02", "single candidate equal to abstention", small([1.5, 1.5], ["a"], ["NONE"], solo), ["NONE"] * 2, [2, 0, 0, 0]),
            ("P02", "integer and float logits equal", small([2, 2.0], ["a"], ["NONE"], solo), ["NONE"] * 2, [2, 0, 0, 0]),
            ("P02", "negative logits, smallest step above", small([-1.0, -0.9999999999999999], ["a"], agents=solo), ["a", "a"], [2, 0, 0, 0]),
            ("P03", "tie, both acceptable", small([1.0, 3.0, 3.0], ok=["a", "b"]), ["a", "a"], [2, 0, 0, 0]),
            ("P03", "tie, only the second acceptable", small([1.0, 3.0, 3.0], ok=["b"]), ["a", "a"], [0, 2, 0, 0]),
            ("P04", "reversed roster, one canonical order", small([1.0, 2.0, 3.0], ok=["b"]), ["b", "b"], [2, 0, 0, 0]),
            ("P04", "every sort key is needed", small([0.0, 9.0, 1.0, 2.0, 3.0], ["o", "p", "r", "q"], ["o"], clash), ["o", "o"], [2, 0, 0, 0])):
        code, report, _ = port.run(*evidence)
        yield (control, name, {"exit": 0, "counts": expected, "choices": choices, "releasedBytes": "not checked"},
               {"exit": code, "counts": counts(report), "choices": port.choices(evidence[1]), "releasedBytes": report.get("releasedBytes")}, None)

    note = "001A's --expect-baseline (exit 5) becomes the report field matchesExpectedCounts; a valid fixture exits 0."
    pick_c2 = C.setter("scores", [16.75, 30.0, 11.875, 25.375, 13.5])

    def flip_acceptable(pair):
        at = next(i for i, raw in enumerate(pair.ref) if json.loads(raw)["key"] == C.MULTI + "/rev")
        pair.edit("ref", at, lambda row: row["scores"].__setitem__(1 + row["order"].index("c7"), 99.0))
    for control, name, change, expected in (
            ("P05", "both directions select an unacceptable agent", lambda p: p.both("ref", pick_c2), [462, 2, 2, 0]),
            ("P06", "both directions abstain", lambda p: p.both("ref", C.setter("scores", [40.0, 12.6875, 11.875, 25.375, 13.5])), [462, 0, 4, 0]),
            ("P07", "one direction changes its choice", lambda p: p.edit("ref", C.REV, pick_c2), [463, 1, 2, 1]),
            ("P07", "flip between two acceptable agents", flip_acceptable, [464, 0, 2, 1])):
        pair = C.Pair(port.gate, port.ref)
        change(pair)
        code, report, _ = port.run(*pair.bytes())
        yield (control, name, {"exit": 0, "counts": expected, "matchesExpectedCounts": False},
               {"exit": code, "counts": counts(report), "matchesExpectedCounts": report.get("matchesExpectedCounts")}, note)
    for release in (True, False):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONHASHSEED"}
        first, second = port.run(port.gate, port.ref, release, env), port.run(port.gate, port.ref, release, {**env, "LC_ALL": "C"})
        yield ("P08", f"two {'release' if release else 'fixture'} runs", {"exits": [0, 0], "identical": True},
               {"exits": [first[0], second[0]], "identical": first[2] == second[2]}, None)


def challenges(port):
    """The reviewer's 11 categories, rebuilt from the reviewer's own fixtures. C11 uses the frozen gate bytes."""
    def raw(rows):
        return b"".join(json.dumps(r, ensure_ascii=True, allow_nan=False).encode() + b"\n" for r in rows)

    gate, refs = ([json.loads(x) for x in data.splitlines()] for data in (port.gate, port.ref))
    full = [464, 0, 2, 0]

    def case(name, gate_bytes, ref_bytes, exit_code, expected_counts=None, code=None, release=False, note=None):
        status, report, _ = port.run(gate_bytes, ref_bytes, release)
        want = {"exit": exit_code, "codes": [code] if code else [], "countsReported": exit_code == 0,
                "releasedBytes": "mismatch" if release else "not checked", "counts": expected_counts or [None] * 4}
        return name.split("-")[0], name, want, {**seen(status, report), "counts": counts(report)}, note

    def pair(scores=None, order=None, ok=None):
        g, r = R.fixtures()
        for i, s in enumerate(scores or []):
            r[i]["scores"] = s
        if order:
            r[0]["order"] = order
        for row in g if ok else []:
            row["ok"] = ok
        return g, r

    yield case("C01-reordered-reference", raw(gate), raw(refs[::-1]), 0, full)
    g, r = pair()
    escaped = raw(g).replace(b'"key": "R/fwd"', b'"key": "R/fwd", "\\u006bey": "R/fwd"', 1)
    yield case("C02-escaped-duplicate", escaped, raw(r), 4, code="JSON_DUPLICATE_MEMBER")
    for name, args, exit_code, expected, code in (
            ("C03-unicode-canonical-tie", {}, 0, [2, 0, 0, 0], None),
            ("C04-unicode-wrong-order", {"order": ["e", "z"]}, 4, None, "REF_ORDER_NOT_CANONICAL"),
            ("C05-valid-altered-logit", {"scores": [[0, 1, 1], [0, 1, 2]]}, 0, [1, 1, 0, 1], None),
            ("C06-extreme-finite", {"scores": [[-1e308, 1e308, 0]] * 2}, 0, [2, 0, 0, 0], None),
            ("C07-smallest-positive-margin", {"scores": [[0, math.nextafter(0.0, 1.0), 0]] * 2}, 0, [2, 0, 0, 0], None),
            ("C08-signed-zero-abstain", {"scores": [[-0.0, 0.0, -1.0]] * 2, "ok": ["NONE"]}, 0, [2, 0, 0, 0], None)):
        g, r = pair(**args)
        yield case(name, raw(g), raw(r), exit_code, expected, code)
    g, r = pair()
    for version, row in enumerate(g, 1):
        row["review_metadata"] = {"purpose": "review", "version": version}
    yield case("C09-unknown-metadata-mismatch", raw(g), raw(r), 4, code="PAIR_FIELD")
    altered = copy.deepcopy(refs)
    for row in altered:
        if row["key"] in ("V000/fwd", "V000/rev"):
            row["scores"][0] -= 0.125
    yield case("C10-altered-release-fixture", raw(gate), raw(altered), 0, full)
    yield case("C11-altered-release-pin", port.gate, raw(altered), 3, code="INPUT_NOT_PINNED", release=True,
               note="Presented in a copied eval/ folder, because the port's release mode takes no paths.")


def extras(port):
    """E: checks added for the port."""
    def contexts(fwd, rev, order):
        rows = []
        for key, context in (("E/fwd", fwd), ("E/rev", rev)):
            agents = [{"id": "x", "name": "N", "capabilities": ["s"], "sharedContext": "EU"}, {"id": "y", "name": "N", "capabilities": ["s"], **context}]
            rows.append({"key": key, "kind": "specialist", "task": "t", "ok": ["x"], "candidates": agents if key == "E/fwd" else agents[::-1]})
        ref = [{"key": r["key"], "order": order, "scores": [0] + [2 if i == "x" else 1 for i in order]} for r in rows]
        return [b"".join(json.dumps(r).encode() + b"\n" for r in part) for part in (rows, ref)]

    null, none, empty = {"sharedContext": None}, {}, {"sharedContext": ""}
    for control, name, args, codes in (
            ("E01", "null context sorts before text", (null, null, ["y", "x"]), []),
            ("E01", "omitted context gives the same order", (none, none, ["y", "x"]), []),
            ("E01", "null context in the wrong order", (null, null, ["x", "y"]), ["REF_ORDER_NOT_CANONICAL"]),
            ("E02", "context is false", ({"sharedContext": False},) * 2 + (["y", "x"],), ["GATE_CANDIDATE"]),
            ("E02", "context is a number", ({"sharedContext": 0},) * 2 + (["y", "x"],), ["GATE_CANDIDATE"]),
            ("E02", "context is a list", ({"sharedContext": []},) * 2 + (["y", "x"],), ["GATE_CANDIDATE"]),
            ("E03", "null against omitted in one pair", (none, null, ["y", "x"]), ["PAIR_CANDIDATE"]),
            ("E03", "null against empty in one pair", (null, empty, ["y", "x"]), ["PAIR_CANDIDATE"])):
        code, report, _ = port.run(*contexts(*args))
        yield (control, name, {"exit": 4 if codes else 0, "codes": codes, "releasedBytes": "not checked", "countsReported": not codes},
               seen(code, report), None)

    # The reviewer's separate scorer against the port's release report.
    gate, refs = ([json.loads(x) for x in data.splitlines()] for data in (port.gate, port.ref))
    theirs, _ = R.reconstruct(gate, refs)
    code, report, _ = port.run(port.gate, port.ref, release=True)
    mine = report.get("results") or {}
    names = {"rows": "gateRows", "pairs": "completePairs", "distinctInputs": "distinctEncodedPayloads", "correct": "correct", "wrong": "wrong",
             "missed": "missed", "flips": "flips", "wrongKeys": "wrongKeys", "missedKeys": "missedKeys"}
    yield ("E04", "release report equals the reviewer's separate reconstruction",
           {"exit": 0, "differing": {}, "pairsWithDifferentScores": len(theirs["pairsWithLogitDifferences"])},
           {"exit": code, "differing": {k: [mine.get(k), theirs[v]] for k, v in names.items() if mine.get(k) != theirs[v]},
            "pairsWithDifferentScores": mine.get("pairsWithDifferentScores")}, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    records = []
    with tempfile.TemporaryDirectory(prefix="rlt-tot-001a-p-") as workdir:
        port = Port(os.path.abspath(args.port), workdir)
        for source in (negatives, integrity, positives, challenges, extras):
            for control, name, expected, observed, note in source(port):
                records.append({"control": control, "subcase": name, "expected": expected, "observed": observed,
                                "result": "PASS" if expected == observed else "FAIL", **({"changedFrom001A": note} if note else {})})
        inputs = {n: hashlib.sha256(d).hexdigest() for n, d in zip(NAMES, (port.gate, port.ref))}
    summary = {}
    for r in records:
        entry = summary.setdefault(r["control"], {"result": "PASS", "subcases": 0})
        entry["subcases"] += 1
        if r["result"] == "FAIL":
            entry["result"] = "FAIL"
            print(json.dumps(r))
    wanted = C.REGISTERED + [f"C{i:02d}" for i in range(1, 12)] + [f"E{i:02d}" for i in range(1, 5)]
    missing = [c for c in wanted if c not in summary]
    if args.out:
        with open(args.out, "w") as handle:
            handle.write(json.dumps({"schema": "rlt-tot-001a-p/controls/1", "inputsSha256": inputs, "controls": summary, "subcases": records},
                                    indent=1, sort_keys=True) + "\n")
    for label, ids in (("registered 001A controls", C.REGISTERED), ("reviewer challenges", wanted[26:37]), ("port checks", wanted[37:])):
        rows = [r for r in records if r["control"] in ids]
        print(f"{sum(summary.get(c, {}).get('result') == 'PASS' for c in ids)}/{len(ids)} {label} "
              f"({sum(r['result'] == 'PASS' for r in rows)}/{len(rows)} subcases)")
    print(f"expectations changed from 001A: {sum('changedFrom001A' in r for r in records)}; not run: {missing}")
    return 1 if missing or any(r["result"] == "FAIL" for r in records) else 0


if __name__ == "__main__":
    sys.exit(main())

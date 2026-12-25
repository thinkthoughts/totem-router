#!/usr/bin/env python3
"""Runs the registered controls N01-N18 and P01-P08 (plus developer extras X..) against the verifier.

  python3 -I controls.py --repo REPO [--verifier FILE] [--only N01,P03] [--out controls.json]

Negative controls change one thing in a temporary copy of the released files. The released bytes are read from REPO's
baseline commit and never written to. A negative control passes only if the exit status AND the exact set of reason
codes match, so a control cannot pass for an unrelated reason. Exit status 0 means every control passed.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = "7bff03da29a65b46c5eefbcccb72b55fff4710d1"
FWD, REV = 0, 1            # V000: four candidates c1..c4, answer c1
MULTI = "V112"             # answers c22 and c7, both scored above abstention; c22 is selected


def dump(row):
    return json.dumps(row).encode()


class Pair:
    """Editable copy of a gate/reference pair. Only edited lines are rewritten."""

    def __init__(self, gate, reference):
        self.gate, self.ref = gate.split(b"\n")[:-1], reference.split(b"\n")[:-1]

    def edit(self, side, line, change):
        rows = getattr(self, side)
        row = json.loads(rows[line])
        rows[line] = dump(change(row) or row)

    def both(self, side, change):
        self.edit(side, FWD, change)
        self.edit(side, REV, change)

    def bytes(self):
        return tuple(b"".join(line + b"\n" for line in rows) for rows in (self.gate, self.ref))


def setter(name, value):
    return lambda row: row.__setitem__(name, value)


def agent_setter(name, value):
    return lambda row: row["candidates"][0].__setitem__(name, value)


def agent_remover(name):
    return lambda row: row["candidates"][0].pop(name) and None


def score_text(token):
    """Replace the first score with literal JSON text, so any token can be tried."""
    def change(pair):
        row = json.loads(pair.ref[FWD])
        row["scores"][0] = "@@"
        pair.ref[FWD] = dump(row).replace(b'"@@"', token)
    return change


def roster(n):
    return [{"id": f"x{i}", "name": "X", "capabilities": ["x"]} for i in range(n)]


def gate_both(change):
    return lambda p: p.both("gate", change)


def gate_rev(change):
    return lambda p: p.edit("gate", REV, change)


def ref_fwd(change):
    return lambda p: p.edit("ref", FWD, change)


def swap_order(row):
    row["order"][0], row["order"][1] = row["order"][1], row["order"][0]


def rename_c2(new):
    def change(row):
        for agent in row["candidates"]:
            if agent["id"] == "c2":
                agent["id"] = new
    return change


def negatives():
    """(control, subcase, expected codes, change). Every one runs in fixture mode and must exit 4."""
    n = []

    def add(control, name, codes, change):
        n.append((control, name, [codes] if isinstance(codes, str) else codes, change))

    add("N01", "delete first reference row", "REF_MISSING", lambda p: p.ref.pop(FWD))
    add("N01", "delete last reference row", "REF_MISSING", lambda p: p.ref.pop())
    add("N02", "repeat a row byte for byte", "REF_KEY_DUPLICATE", lambda p: p.ref.append(p.ref[FWD]))
    add("N02", "repeat a key with other scores", "REF_KEY_DUPLICATE",
        lambda p: p.ref.insert(1, p.ref[FWD].replace(b"16.75", b"99.75")))
    add("N03", "add a row for an unknown key", "REF_EXTRA",
        lambda p: p.ref.append(p.ref[FWD].replace(b"V000/fwd", b"Z999/fwd")))
    add("N04", "repeat a gate row", "GATE_KEY_DUPLICATE", lambda p: p.gate.append(p.gate[FWD]))
    for side, line in (("reverse", REV), ("forward", FWD)):
        add("N05", f"remove the {side} mate from both files", "PAIR_INCOMPLETE",
            lambda p, line=line: (p.gate.pop(line), p.ref.pop(line)))
    add("N06", "reverse task changed", "PAIR_FIELD", gate_rev(setter("task", "another task")))
    add("N06", "reverse acceptable set changed", "PAIR_ANSWER", gate_rev(setter("ok", ["c3"])))
    add("N06", "reverse acceptable set enlarged", "PAIR_ANSWER", gate_rev(setter("ok", ["c1", "c3"])))
    add("N06", "reverse kind changed", "PAIR_FIELD", gate_rev(setter("kind", "orchestrator")))
    add("N06", "reverse category changed", "PAIR_FIELD", gate_rev(setter("cat", "abstain")))
    add("N07", "reverse candidate name changed", "PAIR_CANDIDATE", gate_rev(agent_setter("name", "Ops Planner 2")))
    add("N07", "reverse candidate gains empty sharedContext", "PAIR_CANDIDATE", gate_rev(agent_setter("sharedContext", "")))
    add("N07", "roster not reversed", "PAIR_NOT_REVERSED", gate_rev(lambda r: r["candidates"].reverse()))
    add("N07", "two reverse candidates swapped", "PAIR_NOT_REVERSED",
        gate_rev(lambda r: r["candidates"].insert(0, r["candidates"].pop(1))))
    add("N08", "candidate ID repeated", ["GATE_ID_DUPLICATE"], gate_both(rename_c2("c3")))
    add("N09", "acceptable ID absent", "GATE_ANSWER", gate_both(setter("ok", ["c99"])))
    add("N09", "one of two acceptable IDs absent", "GATE_ANSWER", gate_both(setter("ok", ["c1", "c99"])))
    add("N10", "empty acceptable list", "GATE_ANSWER", gate_both(setter("ok", [])))
    add("N10", "NONE mixed with an ID", "GATE_ANSWER", gate_both(setter("ok", ["c1", "NONE"])))
    add("N10", "acceptable ID repeated", "GATE_ANSWER", gate_both(setter("ok", ["c1", "c1"])))
    add("N10", "acceptable list is a string", "GATE_ANSWER", gate_both(setter("ok", "c1")))
    add("N11", "candidate called NONE", "GATE_ID_RESERVED", gate_both(rename_c2("NONE")))
    add("N11", "candidate called ?", "GATE_ID_RESERVED", gate_both(rename_c2("?")))
    add("N12", "order repeats one ID and omits another", "REF_ORDER", ref_fwd(setter("order", ["c2", "c4", "c1", "c1"])))
    add("N12", "order repeats an ID and omits none", "REF_ORDER", ref_fwd(setter("order", ["c2", "c4", "c1", "c3", "c3"])))
    add("N12", "order omits an ID", "REF_ORDER", ref_fwd(setter("order", ["c2", "c4", "c1"])))
    add("N12", "order adds an ID", "REF_ORDER", ref_fwd(setter("order", ["c2", "c4", "c1", "c3", "c5"])))
    add("N12", "order missing", "REF_ORDER", ref_fwd(lambda r: r.pop("order") and None))
    add("N13", "adjacent IDs swapped", "REF_ORDER_NOT_CANONICAL", ref_fwd(swap_order))
    add("N13", "roster order used", "REF_ORDER_NOT_CANONICAL", ref_fwd(setter("order", ["c1", "c2", "c3", "c4"])))
    add("N14", "one score short", "REF_SCORE_SHAPE", ref_fwd(lambda r: r["scores"].pop() and None))
    add("N14", "one score long", "REF_SCORE_SHAPE", ref_fwd(lambda r: r["scores"].append(1.0)))
    add("N14", "no scores", "REF_SCORE_SHAPE", ref_fwd(setter("scores", [])))
    for token in (b"NaN", b"Infinity", b"-Infinity", b"1e999", b"9" * 401):
        add("N15", "score " + token[:12].decode(), "NUMBER_NOT_FINITE", score_text(token))
    for token in (b"true", b'"16.75"', b"null", b"[1]", b"9" * 390):
        add("N15", "score " + token[:12].decode(), "REF_SCORE_VALUE", score_text(token))
    add("N16", "truncated reference line", "JSON_MALFORMED", lambda p: p.ref.__setitem__(FWD, p.ref[FWD][:-1]))
    add("N16", "truncated gate line", "JSON_MALFORMED", lambda p: p.gate.__setitem__(FWD, p.gate[FWD][:-1]))
    add("N16", "blank line", "JSON_MALFORMED", lambda p: p.ref.insert(1, b""))
    add("N16", "two values on one line", "JSON_MALFORMED", lambda p: p.ref.__setitem__(FWD, p.ref[FWD] + b" {}"))
    add("N16", "invalid UTF-8", "JSON_MALFORMED", lambda p: p.gate.__setitem__(FWD, p.gate[FWD].replace(b"hey", b"h\xff", 1)))
    add("N16", "nesting too deep", "JSON_MALFORMED",
        lambda p: p.ref.__setitem__(FWD, p.ref[FWD][:-1] + b', "x": ' + b"[" * 100000 + b"]" * 100000 + b"}"))
    add("N16", "row is an array", "JSON_NOT_OBJECT", lambda p: p.ref.__setitem__(FWD, b"[]"))
    add("N16", "repeated top-level member", "JSON_DUPLICATE_MEMBER",
        lambda p: p.ref.__setitem__(FWD, p.ref[FWD][:-1] + b', "key": "V000/fwd"}'))
    add("N16", "repeated candidate member", "JSON_DUPLICATE_MEMBER",
        lambda p: p.gate.__setitem__(FWD, p.gate[FWD].replace(b'{"id": "c1"', b'{"id": "c9", "id": "c1"', 1)))
    add("N16", "empty reference file", "FILE_EMPTY", lambda p: p.ref.clear())
    add("N17", "zero candidates", "GATE_ROSTER_SIZE", gate_both(setter("candidates", [])))
    add("N17", "65 candidates", "GATE_ROSTER_SIZE", gate_both(setter("candidates", roster(65))))
    add("N17", "candidates is an object", "GATE_ROSTER_SIZE", gate_both(setter("candidates", {})))
    add("N17", "unknown kind", "GATE_KIND", gate_both(setter("kind", "manager")))
    add("N17", "kind missing", "GATE_KIND", gate_both(lambda r: r.pop("kind") and None))
    add("N17", "blank task", "GATE_TASK", gate_both(setter("task", " \t")))
    add("N17", "task is a number", "GATE_TASK", gate_both(setter("task", 7)))
    add("N17", "category is a number", "GATE_METADATA", gate_both(setter("cat", 7)))
    add("N17", "candidate is a string", "GATE_CANDIDATE", gate_both(lambda r: r["candidates"].__setitem__(0, "c1")))
    for name, value in (("id", 1), ("id", ""), ("name", None), ("capabilities", "x"), ("capabilities", ["x", 1]),
                        ("sharedContext", None)):
        add("N17", f"candidate {name} = {json.dumps(value)}", "GATE_CANDIDATE", gate_both(agent_setter(name, value)))
    for name in ("id", "name", "capabilities"):
        add("N17", f"candidate {name} missing", "GATE_CANDIDATE", gate_both(agent_remover(name)))
    add("N17", "key without direction", "GATE_KEY", lambda p: p.edit("gate", FWD, setter("key", "V000")))
    return n


def small(scores, order=("a", "b"), ok=("a",), agents=None, rev_scores=None):
    """A one-pair synthetic fixture. Canonical order follows the capability text."""
    agents = agents or [{"id": "b", "name": "B", "capabilities": ["two"]}, {"id": "a", "name": "A", "capabilities": ["one"]}]
    row = {"kind": "specialist", "task": "synthetic", "ok": list(ok)}
    gate = [{"key": "S1/fwd", **row, "candidates": agents}, {"key": "S1/rev", **row, "candidates": agents[::-1]}]
    ref = [{"key": "S1/fwd", "scores": scores, "order": list(order)},
           {"key": "S1/rev", "scores": rev_scores or scores, "order": list(order)}]
    return tuple(b"".join(dump(r) + b"\n" for r in rows) for rows in (gate, ref))


class Runner:
    def __init__(self, repo, verifier, workdir):
        self.repo, self.verifier, self.workdir, self.count = repo, verifier, workdir, 0
        self.gate, self.ref = (subprocess.run(["git", "-C", repo, "show", f"{BASELINE}:eval/{name}"], check=True,
                                              stdout=subprocess.PIPE).stdout
                               for name in ("gate.jsonl", "reference_scores.jsonl"))

    def pair(self):
        return Pair(self.gate, self.ref)

    def verify(self, gate, ref, *flags, mode="fixture", env=None, cwd=None):
        """Returns (exit status, stdout, semantic report or {}, decisions by key)."""
        self.count += 1
        folder = os.path.join(self.workdir, str(self.count))
        os.mkdir(folder)
        paths = [os.path.join(folder, name) for name in ("gate.jsonl", "ref.jsonl", "decisions.jsonl")]
        for path, data in zip(paths, (gate, ref)):
            with open(path, "wb") as handle:
                handle.write(data)
        command = [sys.executable, "-I", self.verifier, "--mode", mode, "--gate", paths[0], "--reference", paths[1],
                   "--decisions-out", paths[2], *flags] + (["--repo", self.repo] if mode == "release" else [])
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd)
        try:
            semantic = json.loads(done.stdout)["semantic"]
        except (ValueError, KeyError):
            semantic = {}
        decisions = {}
        if os.path.exists(paths[2]):
            with open(paths[2]) as handle:
                decisions = {row["key"]: row["choice"] for row in map(json.loads, handle)}
        return done.returncode, done.stdout, semantic, decisions


def counts(semantic):
    results = semantic.get("results") or {}
    return [results.get(name) for name in ("correct", "wrong", "missed", "flips")]


def positives(run):
    """Yields (control, subcase, expected, observed)."""
    def fixture(control, name, evidence, expected_choices, expected_counts):
        status, _, semantic, decisions = run.verify(*evidence)
        yield (control, name,
               {"exit": 0, "verdict": "FIXTURE_EVALUATED", "authenticity": "NOT_CLAIMED", "choices": expected_choices,
                "counts": expected_counts},
               {"exit": status, "verdict": semantic.get("verdict"), "authenticity": semantic.get("releaseAuthenticity"),
                "choices": [decisions.get("S1/fwd"), decisions.get("S1/rev")], "counts": counts(semantic)})

    solo = [{"id": "a", "name": "A", "capabilities": ["one"]}]
    yield from fixture("P01", "single candidate above abstention", small([1.0, 1.5], ["a"], agents=solo), ["a", "a"], [2, 0, 0, 0])
    yield from fixture("P02", "single candidate equal to abstention", small([1.5, 1.5], ["a"], ["NONE"], solo), ["NONE"] * 2, [2, 0, 0, 0])
    yield from fixture("P02", "integer and float logits equal", small([2, 2.0], ["a"], ["NONE"], solo), ["NONE"] * 2, [2, 0, 0, 0])
    yield from fixture("P02", "negative logits, smallest step above", small([-1.0, -0.9999999999999999], ["a"], agents=solo), ["a", "a"], [2, 0, 0, 0])
    yield from fixture("P03", "tie, both acceptable", small([1.0, 3.0, 3.0], ok=["a", "b"]), ["a", "a"], [2, 0, 0, 0])
    yield from fixture("P03", "tie, only the second acceptable", small([1.0, 3.0, 3.0], ok=["b"]), ["a", "a"], [0, 2, 0, 0])
    yield from fixture("P04", "reversed roster, one canonical order", small([1.0, 2.0, 3.0], ok=["b"]), ["b", "b"], [2, 0, 0, 0])
    clash = [{"id": i, "name": n, "capabilities": c, **({"sharedContext": s} if s is not None else {})} for i, n, c, s in (
        ("p", "N", ["z", "a"], None), ("q", "N", ["a", "z"], "ctx"), ("r", "M", ["a", "z"], "ctx"), ("o", "N", ["a", "z"], ""))]
    yield from fixture("P04", "every sort key is needed", small([0.0, 9.0, 1.0, 2.0, 3.0], ["o", "p", "r", "q"], ["o"], clash),
                       ["o", "o"], [2, 0, 0, 0])

    def altered(control, name, change, expected_counts, differing):
        pair = run.pair()
        change(pair)
        evidence = pair.bytes()
        for flags, exit_status, verdict in (([], 0, "FIXTURE_EVALUATED"), (["--expect-baseline"], 5, "BASELINE_MISMATCH")):
            status, _, semantic, _ = run.verify(*evidence, *flags)
            yield (control, name + (", compared with the baseline" if flags else ""),
                   {"exit": exit_status, "verdict": verdict, "structure": "VALID", "counts": expected_counts, "differs": differing},
                   {"exit": status, "verdict": semantic.get("verdict"), "structure": semantic.get("structure", {}).get("status"),
                    "counts": counts(semantic), "differs": sorted(semantic.get("baselineComparison", {}).get("differences", {}))})

    pick_c2 = setter("scores", [16.75, 30.0, 11.875, 25.375, 13.5])
    yield from altered("P05", "both directions select an unacceptable agent", lambda p: p.both("ref", pick_c2),
                       [462, 2, 2, 0], ["correct", "wrong", "wrongKeys"])
    yield from altered("P06", "both directions abstain", lambda p: p.both("ref", setter("scores", [40.0, 12.6875, 11.875, 25.375, 13.5])),
                       [462, 0, 4, 0], ["correct", "missed", "missedKeys"])
    yield from altered("P07", "one direction changes its choice", lambda p: p.edit("ref", REV, pick_c2),
                       [463, 1, 2, 1], ["correct", "flips", "wrong", "wrongKeys"])

    def flip_acceptable(pair):
        line = next(i for i, raw in enumerate(pair.ref) if json.loads(raw)["key"] == MULTI + "/rev")
        pair.edit("ref", line, lambda row: row["scores"].__setitem__(1 + row["order"].index("c7"), 99.0))
    yield from altered("P07", "flip between two acceptable agents", flip_acceptable, [464, 0, 2, 1], ["flips"])

    for mode in ("release", "fixture"):
        environment = {k: v for k, v in os.environ.items() if k != "PYTHONHASHSEED"}
        first = run.verify(run.gate, run.ref, mode=mode, env=environment)
        second = run.verify(run.gate, run.ref, mode=mode, env={**environment, "TZ": "Asia/Tokyo", "LC_ALL": "C"}, cwd=run.workdir)
        digests = [hashlib.sha256(r[1]).hexdigest() for r in (first, second)]
        yield ("P08", f"two {mode} runs", {"exits": [0, 0], "identical": True},
               {"exits": [first[0], second[0]], "identical": digests[0] == digests[1]})


def integrity(run):
    """N18: valid structure, changed bytes. X01 shows what the same bytes look like without the pin."""
    def bump(pair):
        pair.ref[FWD] = pair.ref[FWD].replace(b"25.375", b"25.5")
    cases = (
        ("score changed, decision unchanged", bump, "eval/reference_scores.jsonl"),
        ("timing field changed", lambda p: p.ref.__setitem__(FWD, p.ref[FWD].replace(b'"tokens": 224', b'"tokens": 225')), "eval/reference_scores.jsonl"),
        ("reference rows reordered", lambda p: p.ref.reverse(), "eval/reference_scores.jsonl"),
        ("one space added to the gate", lambda p: p.gate.__setitem__(FWD, p.gate[FWD] + b" "), "eval/gate.jsonl"),
    )
    for name, change, file in cases:
        pair = run.pair()
        change(pair)
        status, _, semantic, _ = run.verify(*pair.bytes(), mode="release")
        yield ("N18", name,
               {"exit": 3, "verdict": "REFUSED_INTEGRITY", "codes": [["INPUT_NOT_PINNED", file]], "structure": "VALID", "baseline": "MATCH"},
               {"exit": status, "verdict": semantic.get("verdict"),
                "codes": [[f["code"], f["file"]] for f in semantic.get("integrity", {}).get("findings", [])],
                "structure": semantic.get("structure", {}).get("status"),
                "baseline": semantic.get("baselineComparison", {}).get("status")})
    pair = run.pair()
    bump(pair)
    status, _, semantic, _ = run.verify(*pair.bytes(), "--expect-baseline")
    yield ("X01", "a plausible fabricated score passes structure and scoring; only the byte pin catches it",
           {"exit": 0, "authenticity": "NOT_CLAIMED", "verdict": "FIXTURE_EVALUATED"},
           {"exit": status, "authenticity": semantic.get("releaseAuthenticity"), "verdict": semantic.get("verdict")})


def run_controls(repo, verifier=None, only=None):
    repo = os.path.abspath(repo)
    verifier = os.path.abspath(verifier or os.path.join(HERE, "verify_router_evidence.py"))
    records = []

    def record(control, name, expected, observed):
        records.append({"control": control, "subcase": name, "expected": expected, "observed": observed,
                        "result": "PASS" if expected == observed else "FAIL"})

    with tempfile.TemporaryDirectory(prefix="rlt-tot-001a-") as workdir:
        run = Runner(repo, verifier, workdir)
        before = [hashlib.sha256(d).hexdigest() for d in (run.gate, run.ref)]
        for control, name, codes, change in negatives():
            if only and control not in only:
                continue
            pair = run.pair()
            change(pair)
            status, _, semantic, _ = run.verify(*pair.bytes())
            record(control, name,
                   {"exit": 4, "verdict": "REFUSED_STRUCTURE", "codes": codes, "metricsReported": False},
                   {"exit": status, "verdict": semantic.get("verdict"), "codes": semantic.get("structure", {}).get("codes"),
                    "metricsReported": semantic.get("results") is not None})
        for source, ids in ((integrity, {"N18", "X01"}), (positives, {f"P0{i}" for i in range(1, 9)})):
            if not only or ids & set(only):
                for item in source(run):
                    if not only or item[0] in only:
                        record(*item)
        after = [hashlib.sha256(d).hexdigest() for d in (run.gate, run.ref)]
    records.sort(key=lambda r: r["control"])
    by_control = {}
    for r in records:
        entry = by_control.setdefault(r["control"], {"result": "PASS", "subcases": 0})
        entry["subcases"] += 1
        if r["result"] != "PASS":
            entry["result"] = "FAIL"
    return {"schema": "rlt-tot-001a/controls/1", "baselineInputsSha256": before, "baselineInputsUnchanged": before == after,
            "controls": by_control, "subcases": records}


REGISTERED = [f"N{i:02d}" for i in range(1, 19)] + [f"P{i:02d}" for i in range(1, 9)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--verifier")
    parser.add_argument("--only", help="comma-separated control IDs")
    parser.add_argument("--out")
    args = parser.parse_args()
    only = args.only.split(",") if args.only else None
    report = run_controls(args.repo, args.verifier, only)
    if args.out:
        with open(args.out, "w") as handle:
            handle.write(json.dumps(report, sort_keys=True, indent=1) + "\n")
    for r in report["subcases"]:
        if r["result"] != "PASS":
            print(json.dumps(r))
    failed = [c for c, e in report["controls"].items() if e["result"] != "PASS"]
    missing = [] if only else [c for c in REGISTERED if c not in report["controls"]]
    print(f"{len(report['controls']) - len(failed)}/{len(report['controls'])} controls and "
          f"{sum(r['result'] == 'PASS' for r in report['subcases'])}/{len(report['subcases'])} subcases passed; "
          f"failed: {failed}; not run: {missing}")
    return 1 if failed or missing or not report["baselineInputsUnchanged"] else 0


if __name__ == "__main__":
    sys.exit(main())

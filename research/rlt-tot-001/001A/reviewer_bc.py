#!/usr/bin/env python3
"""Independent reviewer Parts B/C; expectations fixed before reading controls.py.

Use: python3 -I reviewer_bc.py --source PINNED_CHECKOUT --out NEW_DIR
No model imports, no network, no developer scorer used in Part B.
Part C invokes only the candidate CLI as a black box. All outcomes are retained.
"""
import argparse
import collections
import copy
import hashlib
import json
import math
import pathlib
import subprocess
import sys

PIN = "519e4809e201c618f91e92370d8cb29e3ecfbeb4"
D = "research/rlt-tot-001/001A"
PINS = {
    "gate.jsonl": "fc716f54e45caa15593d39ae113959b86294f55ae25c22c7eb71ac1944f38725",
    "reference_scores.jsonl": "1a3ce42bacb0a115db8913bd32afcdfc380fee52957c7a4afc1e187d5f3ec82a",
}
COUNTS = dict(gateRows=466, referenceRows=466, completePairs=233,
              correct=464, wrong=0, missed=2, flips=0)
EXPECTED_MISSES = ["U029/fwd", "U029/rev"]

def read(p):
    def unique(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("duplicate member: " + k)
            result[k] = v
        return result
    return [json.loads(line, object_pairs_hook=unique) for line in p.read_text(encoding="utf-8").splitlines()]

def write(p, obj):
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")

def dump(p, rows):
    p.write_text("".join(json.dumps(x, ensure_ascii=True, allow_nan=False) + "\n" for x in rows), encoding="utf-8")

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def canonical(r):
    return sorted(r["candidates"], key=lambda c: (tuple(sorted(c["capabilities"])),
                 c.get("sharedContext", ""), c["name"], c["id"]))

def reconstruct(gate, reference):
    g = {x["key"]: x for x in gate}
    r = {x["key"]: x for x in reference}
    assert len(g) == len(gate) and len(r) == len(reference)
    assert g.keys() == r.keys()
    decisions, misses, wrong, ties, inputs = {}, [], [], [], set()
    for k, item in g.items():
        scores = r[k]["scores"]
        roster = canonical(item)
        assert r[k]["order"] == [c["id"] for c in roster]
        assert len(scores) == len(roster) + 1 and all(math.isfinite(s) for s in scores)
        # Independent selection: stable sorting descending, with abstention first.
        # Python sort is stable; earlier index wins every tie.
        ranking = sorted(enumerate(scores), key=lambda t: t[1], reverse=True)
        position = ranking[0][0]
        choice = "NONE" if position == 0 else roster[position-1]["id"]
        decisions[k] = choice
        if choice not in item["ok"]:
            (misses if choice == "NONE" else wrong).append(k)
        if scores[1:].count(max(scores[1:])) > 1:
            ties.append(k)
        # Exact encoded payload fields, excluding symbols determined by order.
        inputs.add(json.dumps([item["kind"], item["task"],
                   [[c["name"], c["capabilities"], c.get("sharedContext", "")] for c in roster]],
                   ensure_ascii=False, separators=(",", ":")))
    fwd = [k for k in g if k.endswith("/fwd")]
    rev = [k for k in g if k.endswith("/rev")]
    assert len(fwd) == len(rev) and len(g) == len(fwd) + len(rev)
    flips, diffs = [], []
    for k in fwd:
        mate = k[:-4] + "/rev"
        left, right = g[k], g[mate]
        assert left["candidates"] == right["candidates"][::-1]
        assert {a:b for a,b in left.items() if a not in ("key","candidates")} == {
            a:b for a,b in right.items() if a not in ("key","candidates")}
        if decisions[k] != decisions[mate]:
            flips.append(k[:-4])
        if r[k]["scores"] != r[mate]["scores"]:
            diffs.append(k[:-4])
    result = dict(gateRows=len(gate), referenceRows=len(reference), completePairs=len(fwd),
                  correct=len(gate)-len(misses)-len(wrong), wrong=len(wrong), missed=len(misses), flips=len(flips),
                  missedKeys=sorted(misses), wrongKeys=sorted(wrong), tiedTopKeys=sorted(ties),
                  pairsWithLogitDifferences=sorted(diffs), distinctEncodedPayloads=len(inputs))
    result["matchesRegistered"] = all(result[k] == v for k,v in COUNTS.items()) and result["missedKeys"] == EXPECTED_MISSES
    return result, decisions

def fixtures():
    # 'Z' sorts before 'é' under Python Unicode code-point ordering.
    a = {"id":"z","name":"Z","capabilities":["same"]}
    b = {"id":"e","name":"é","capabilities":["same"]}
    g = [{"key":"R/fwd","kind":"specialist","task":"Review evidence","candidates":[b,a],"ok":["z"]},
         {"key":"R/rev","kind":"specialist","task":"Review evidence","candidates":[a,b],"ok":["z"]}]
    r = [{"key":x["key"],"order":["z","e"],"scores":[0,1,1]} for x in g]
    return copy.deepcopy(g), copy.deepcopy(r)

def small(correct, wrong, missed, flips=0):
    return dict(gateRows=2, referenceRows=2, completePairs=1, correct=correct,
                wrong=wrong, missed=missed, flips=flips)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    a = ap.parse_args()
    src = a.source.resolve()
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    assert subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"], text=True).strip() == PIN
    for name, exp in PINS.items():
        assert sha(src/"eval"/name) == exp
    gate = read(src/"eval"/"gate.jsonl")
    refs = read(src/"eval"/"reference_scores.jsonl")
    b, decisions = reconstruct(gate, refs)
    write(out/"part-b.json", b)
    write(out/"part-b-decisions.json", decisions)
    print("PART B", json.dumps(b, ensure_ascii=True), flush=True)

    cases = []
    def case(name, g, r, exitcode, metrics=None, code=None, mode="fixture", raw_gate=None):
        p = out/name
        p.mkdir()
        gp, rp = p/"gate.jsonl", p/"reference.jsonl"
        dump(gp,g)
        dump(rp,r)
        if raw_gate is not None:
            gp.write_text(raw_gate, encoding="utf-8")
        cases.append((name,p,gp,rp,exitcode,metrics,code,mode))

    # Fixed expectations; all materials and expected outputs written before first CLI invocation.
    case("C01-reordered-reference", gate, refs[::-1], 0, COUNTS)
    g,r = fixtures()
    raw = "".join(json.dumps(x, ensure_ascii=True)+"\n" for x in g)
    # Duplicate key via escape, with both names decoding to 'key'.
    raw = raw.replace('"key": "R/fwd"', '"key": "R/fwd", "\\u006bey": "R/fwd"', 1)
    assert "\\u006bey" in raw
    case("C02-escaped-duplicate",g,r,4,code="JSON_",raw_gate=raw)
    g,r = fixtures()
    case("C03-unicode-canonical-tie",g,r,0,small(2,0,0))
    r[0]["order"] = ["e","z"]
    case("C04-unicode-wrong-order",g,r,4,code="REF_ORDER_NOT_CANONICAL")
    g,r = fixtures()
    # Structurally valid, plausible score change: wrong choice on one direction.
    r[1]["scores"] = [0,1,2]
    case("C05-valid-altered-logit",g,r,0,small(1,1,0,1))
    g,r = fixtures()
    for x in r:
        x["scores"] = [-1e308,1e308,0]
    case("C06-extreme-finite",g,r,0,small(2,0,0))
    g,r = fixtures()
    for x in r:
        x["scores"] = [0,math.nextafter(0.0,1.0),0]
    case("C07-smallest-positive-margin",g,r,0,small(2,0,0))
    g,r = fixtures()
    for x in r:
        x["scores"] = [-0.0,0.0,-1.0]
    for x in g:
        x["ok"] = ["NONE"]
    case("C08-signed-zero-abstain",g,r,0,small(2,0,0))
    g,r = fixtures()
    g[0]["review_metadata"] = {"purpose":"review","version":1}
    g[1]["review_metadata"] = {"purpose":"review","version":2}
    case("C09-unknown-metadata-mismatch",g,r,4,code="PAIR_FIELD")
    altered = copy.deepcopy(refs)
    for row in altered:
        if row["key"] in ("V000/fwd","V000/rev"):
            row["scores"][0] -= 0.125
    assert altered != refs
    case("C10-altered-release-fixture",gate,altered,0,COUNTS)
    case("C11-altered-release-pin",gate,altered,3,code="INPUT_NOT_PINNED",mode="release")

    # Preserve the exact frozen gate bytes; modify only the two selected reference rows.
    (out/"C11-altered-release-pin"/"gate.jsonl").write_bytes((src/"eval"/"gate.jsonl").read_bytes())
    edited = {row["key"]:row for row in altered if row["key"] in ("V000/fwd","V000/rev")}
    original = (src/"eval"/"reference_scores.jsonl").read_bytes().splitlines(keepends=True)
    patched = []
    for line in original:
        key = json.loads(line)["key"]
        patched.append((json.dumps(edited[key])+"\n").encode() if key in edited else line)
    (out/"C11-altered-release-pin"/"reference.jsonl").write_bytes(b"".join(patched))

    plan = [{"case":n,"exit":e,"metrics":m,"codePrefix":c,"mode":mode,
             "gateSha256":sha(gp),"referenceSha256":sha(rp)}
            for n,p,gp,rp,e,m,c,mode in cases]
    write(out/"challenge-plan.json",plan)
    results = []
    for n,p,gp,rp,e,m,c,mode in cases:
        command = [sys.executable,"-I",str(src/D/"verify_router_evidence.py"),
                   "--mode",mode,"--gate",str(gp),"--reference",str(rp)]
        if mode=="release":
            command += ["--repo",str(src)]
        proc = subprocess.run(command,capture_output=True)
        (p/"stdout.json").write_bytes(proc.stdout)
        (p/"stderr.txt").write_bytes(proc.stderr)
        write(p/"command.json",command)
        failures = []
        if proc.returncode != e:
            failures.append("exit code")
        try:
            sem = json.loads(proc.stdout)["semantic"]
            if sem.get("exitStatus") != e:
                failures.append("semantic exit")
            if mode=="fixture" and sem.get("releaseAuthenticity")!="NOT_CLAIMED":
                failures.append("fixture authenticity")
            if m is not None:
                metrics = sem.get("results") or {}
                if any(metrics.get(k)!=v for k,v in m.items()):
                    failures.append("metrics")
                if sem.get("structure",{}).get("status")!="VALID":
                    failures.append("structure")
            if e==4 and sem.get("results") is not None:
                failures.append("invalid input yielded results")
            if c is not None:
                # Code prefixes compared against structured diagnostic values only.
                codes = sem.get("structure",{}).get("codes",[])
                def strings(v):
                    if isinstance(v,str):
                        yield v
                    elif isinstance(v,list):
                        for x in v:
                            yield from strings(x)
                    elif isinstance(v,dict):
                        for x in v.values():
                            yield from strings(x)
                if not any(s.startswith(c) for s in strings([codes,sem.get("integrity",{}).get("findings",[])])):
                    failures.append("diagnostic code")
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            failures.append("invalid report: "+str(exc))
        result = {"case":n,"expectedExit":e,"actualExit":proc.returncode,
                  "result":"FAIL" if failures else "PASS","mismatches":failures}
        write(p/"outcome.json",result)
        results.append(result)
        print(result["result"],n,failures,flush=True)
    summary = {"candidate":PIN,"partB":"PASS" if b["matchesRegistered"] else "FAIL",
               "partC":results,"pass":sum(x["result"]=="PASS" for x in results),"total":len(results),
               "finalAcceptance":"NOT DECIDED"}
    write(out/"summary.json",summary)
    with (out/"MANIFEST.sha256").open("w",encoding="utf-8") as handle:
        for p in sorted(out.rglob("*")):
            if p.is_file() and p.name!="MANIFEST.sha256":
                handle.write(sha(p)+"  "+p.relative_to(out).as_posix()+"\n")
    print(json.dumps(summary),flush=True)
    return 0 if b["matchesRegistered"] and summary["pass"]==summary["total"] else 1

if __name__=="__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""RLT-TOT-001A-P independent reviewer R1 (fixture correction only).

R0 8cda68e478e79d8a63e64cf13552a2e4014d20b5 Q03 failed on VPS. The pair factory deep-copied the whole list, preserving candidate object aliasing across directions. Removing the reverse context thus removed both contexts. R1 independently copies each row and asserts the intended mixed raw metadata before invocation. All expectations unchanged; preserve R0 evidence.

No inference or model imports. Test the CLI as a black box.
Run: python3 -I port_reviewer.py --source PINNED_PORT_CHECKOUT --out NEW_DIR
"""
import argparse
import copy
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

PIN = "ac5f9af6135a7ac6041c0271fe8dda1db57b90c4"
BASE = "f4e9340056248211720ab7f95a0ce16f42d3ab8a"
INPUTS = {"gate.jsonl": "fc716f54e45caa15593d39ae113959b86294f55ae25c22c7eb71ac1944f38725",
          "reference_scores.jsonl": "1a3ce42bacb0a115db8913bd32afcdfc380fee52957c7a4afc1e187d5f3ec82a"}
FULL = dict(rows=466,pairs=233,distinctInputs=233,correct=464,wrong=0,missed=2,
            flips=0,pairsWithDifferentScores=0,wrongKeys=[],missedKeys=["U029/fwd","U029/rev"])

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def write(p, v):
    p.write_text(json.dumps(v, indent=2, sort_keys=True)+"\n", encoding="utf-8")

def jsonl(p, rows):
    p.write_text("".join(json.dumps(row, ensure_ascii=True, allow_nan=False)+"\n" for row in rows),encoding="utf-8")

def pair(key, task="Review the submitted evidence", kind="specialist", null=True, ids=("a","b")):
    first = {"id":ids[0],"name":"Zeta","capabilities":["review"]}
    if null:
        first["sharedContext"] = None
    second = {"id":ids[1],"name":"Alpha","capabilities":["review"],"sharedContext":"evidence"}
    g = [{"key":key+"/fwd","kind":kind,"task":task,"candidates":[second,first],"ok":[ids[0]]},
         {"key":key+"/rev","kind":kind,"task":task,"candidates":[first,second],"ok":[ids[0]]}]
    # Canonical context precedes name: null / omitted sorts before evidence.
    r = [{"key":x["key"],"order":list(ids),"scores":[0,3,2]} for x in g]
    return [copy.deepcopy(row) for row in g],[copy.deepcopy(row) for row in r]

def small(n, distinct):
    return dict(rows=n,pairs=n//2,distinctInputs=distinct,correct=n,wrong=0,missed=0,
                flips=0,pairsWithDifferentScores=0,wrongKeys=[],missedKeys=[])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=pathlib.Path,required=True)
    p.add_argument("--out",type=pathlib.Path,required=True)
    args=p.parse_args()
    src=args.source.resolve()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    script=src/"eval"/"verify_reference.py"
    assert subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"],text=True).strip()==PIN
    assert subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD^"],text=True).strip()==BASE
    for n,h in INPUTS.items():
        assert sha(src/"eval"/n)==h
    cases=[]

    def fixture(name,g,r,expected):
        folder=out/name
        folder.mkdir()
        gp,rp=folder/"gate.jsonl",folder/"reference_scores.jsonl"
        jsonl(gp,g);jsonl(rp,r)
        cases.append((name,folder,[sys.executable,"-I",str(script),"--fixture",str(gp),str(rp)],gp,rp,expected))

    def release(name, transform, expected):
        folder=out/name
        folder.mkdir()
        gp,rp=folder/"gate.jsonl",folder/"reference_scores.jsonl"
        for filename in ("gate.jsonl","reference_scores.jsonl","verify_reference.py"):
            shutil.copyfile(src/"eval"/filename,folder/filename)
        transform(gp,rp)
        # Different cwd, no checkout history in copied folder.
        cases.append((name,folder,[sys.executable,"-I",str(folder/"verify_reference.py")],gp,rp,expected))

    g,r=pair("P")
    fixture("Q01-null-both-directions",g,r,{"exitZero":True,"results":small(2,1)})
    g,r=pair("P",null=False)
    fixture("Q02-omitted-both-directions",g,r,{"exitZero":True,"results":small(2,1)})
    g,r=pair("P")
    del g[1]["candidates"][0]["sharedContext"]
    assert g[0]["candidates"][1]["id"] == g[1]["candidates"][0]["id"] == "a"
    assert "sharedContext" in g[0]["candidates"][1] and g[0]["candidates"][1]["sharedContext"] is None
    assert "sharedContext" not in g[1]["candidates"][0]
    fixture("Q03-null-omission-mismatch",g,r,{"exitZero":False,"results":None,"code":"PAIR_CANDIDATE"})
    g,r=pair("P")
    for key,task,kind in [("Q","Different task","specialist"),("R","Review the submitted evidence","orchestrator")]:
        a,b=pair(key,task,kind)
        g+=a;r+=b
    fixture("Q04-task-and-kind-distinct",g,r,{"exitZero":True,"results":small(6,3)})
    g,r=pair("P")
    a,b=pair("Q",ids=("different-a","different-b"))
    g+=a;r+=b
    fixture("Q05-agent-ids-not-in-payload",g,r,{"exitZero":True,"results":small(4,1)})
    gate=[json.loads(line) for line in (src/"eval"/"gate.jsonl").read_text(encoding="utf-8").splitlines()]
    refs=[json.loads(line) for line in (src/"eval"/"reference_scores.jsonl").read_text(encoding="utf-8").splitlines()]
    altered=copy.deepcopy(refs)
    changed=[x for x in altered if x["key"]=="V000/fwd"]
    assert len(changed)==1
    changed[0]["scores"][0]-=0.125
    fixture("Q06-unchanged-choice-different-logit",gate,altered,
            {"exitZero":True,"results":dict(FULL,pairsWithDifferentScores=1),"matchesExpectedCounts":False})
    g,r=[],[]
    for i in range(21):
        a,b=pair("L%02d"%i)
        g+=a;r+=b
    fixture("Q07-diagnostic-cap",g,r[:1],
            {"exitZero":False,"results":None,"code":"REF_MISSING","problemCount":41,"visibleProblems":20})
    release("Q08-exported-byte-match",lambda gp,rp:None,{"exitZero":True,"results":FULL,"releasedBytes":"match","matchesExpectedCounts":True})
    def crlf(gp,rp):
        original=rp.read_bytes()
        assert b"\r\n" not in original and b"\n" in original
        rp.write_bytes(original.replace(b"\n",b"\r\n"))
    release("Q09-crlf-byte-refusal",crlf,{"exitZero":False,"results":None,"releasedBytes":"mismatch"})

    plan=[{"case":n,"expected":e,"gateSha256":sha(gp),"referenceSha256":sha(rp)} for n,d,c,gp,rp,e in cases]
    write(out/"challenge-plan.json",plan)
    outcomes=[]
    for n,d,c,gp,rp,e in cases:
        proc=subprocess.run(c,cwd=out,capture_output=True)
        (d/"stdout.json").write_bytes(proc.stdout)
        (d/"stderr.txt").write_bytes(proc.stderr)
        write(d/"command.json",c)
        errors=[]
        if (proc.returncode==0)!=e["exitZero"]:
            errors.append("exit")
        try:
            report=json.loads(proc.stdout)
            results=report.get("results")
            if e["results"] is None:
                if results is not None:errors.append("refused evidence reported counts")
            elif results is None or any(results.get(k)!=v for k,v in e["results"].items()):
                errors.append("counts")
            for field in ("releasedBytes","matchesExpectedCounts"):
                if field in e and report.get(field)!=e[field]:
                    errors.append(field)
            if "--fixture" in c and report.get("releasedBytes")!="not checked":
                errors.append("fixture authenticity")
            if "code" in e and e["code"] not in report.get("problemCounts",{}):
                errors.append("reason: "+e["code"])
            if "problemCount" in e and report.get("problemCounts",{}).get(e["code"])!=e["problemCount"]:
                errors.append("total diagnostic count")
            if "visibleProblems" in e and len(report.get("problems",[]))!=e["visibleProblems"]:
                errors.append("diagnostic cap")
        except (ValueError,TypeError,AttributeError) as exc:
            errors.append("invalid report "+str(exc))
        result={"case":n,"exit":proc.returncode,"result":"FAIL" if errors else "PASS","mismatches":errors}
        write(d/"outcome.json",result)
        outcomes.append(result)
        print(result["result"],n,errors,flush=True)
    summary={"candidate":PIN,"base":BASE,"total":len(outcomes),"pass":sum(x["result"]=="PASS" for x in outcomes),
             "outcomes":outcomes,"finalAcceptance":"NOT DECIDED"}
    write(out/"summary.json",summary)
    with (out/"MANIFEST.sha256").open("w",encoding="utf-8") as f:
        for path in sorted(out.rglob("*")):
            if path.is_file() and path.name!="MANIFEST.sha256":
                f.write(sha(path)+"  "+path.relative_to(out).as_posix()+"\n")
    print(json.dumps(summary),flush=True)
    return int(summary["pass"]!=summary["total"])

if __name__=="__main__":
    raise SystemExit(main())

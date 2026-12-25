#!/usr/bin/env python3
"""Fresh-checkout replay of RLT-TOT-001A, producing a sealed evidence archive.

  python3 -I replay.py --source https://github.com/thinkthoughts/totem-router --commit CANDIDATE --out NEW_DIR --role ROLE

Clones SOURCE into NEW_DIR, checks out CANDIDATE and runs every step from that checkout. Each step's command, stdout,
stderr and exit status are kept. The deterministic outputs are compared with the results committed in the candidate.
Needs Python 3.10+ and git. The clone is the only network use. Exit status 0 means every step passed.
"""
import argparse
import datetime
import gzip
import hashlib
import json
import os
import platform
import subprocess
import sys
import tarfile

REGISTRATION = "7c1f7c3e2b91242121771b103f510aa9d637d6f7"
BASELINE = "7bff03da29a65b46c5eefbcccb72b55fff4710d1"
HOME = "research/rlt-tot-001/001A"
DETERMINISTIC = ("release_report.json", "decisions.jsonl", "controls.json", "sensitivity.json", "source_inspection.json")


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True)
    parser.add_argument("--commit", required=True, help="full 40-character commit ID")
    parser.add_argument("--out", required=True, help="directory to create")
    parser.add_argument("--role", required=True, choices=("developer", "independent"))
    args = parser.parse_args()
    if len(args.commit) != 40:
        parser.error("--commit needs the full 40-character ID")
    out = os.path.abspath(args.out)
    os.makedirs(out)  # refuses to reuse a directory
    evidence, checkout = os.path.join(out, "evidence"), os.path.join(out, "checkout")
    os.makedirs(os.path.join(evidence, "logs"))
    steps = []

    def step(name, command, expected=0, save=None, expect_stdout=None):
        started = now()
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        prefix = os.path.join(evidence, "logs", f"{len(steps) + 1:02d}-{name}")
        for suffix, data in ((".stdout", done.stdout), (".stderr", done.stderr)):
            with open(prefix + suffix, "wb") as handle:
                handle.write(data)
        if save:
            with open(os.path.join(evidence, save), "wb") as handle:
                handle.write(done.stdout)
        passed = done.returncode == expected and (expect_stdout is None or done.stdout.decode().strip() == expect_stdout)
        steps.append({"step": name, "command": [c.replace(out, "$OUT") for c in command], "started": started, "finished": now(),
                      "exit": done.returncode, "expectedExit": expected, "result": "PASS" if passed else "FAIL"})
        print(f"{steps[-1]['result']}  {name}", flush=True)
        return passed

    git = ["git", "-C", checkout]
    work = os.path.join(checkout, HOME)
    python = [sys.executable, "-I"]
    inputs = [os.path.join(checkout, "eval", n) for n in ("gate.jsonl", "reference_scores.jsonl")]
    release = python + [os.path.join(work, "verify_router_evidence.py"), "--mode", "release", "--repo", checkout,
                        "--gate", inputs[0], "--reference", inputs[1]]

    ready = (step("clone", ["git", "-c", "core.autocrlf=false", "clone", "--quiet", "--no-checkout", args.source, checkout])
             and step("checkout", git + ["-c", "advice.detachedHead=false", "-c", "core.autocrlf=false", "checkout", "--quiet", "--detach", args.commit])
             and step("head-is-candidate", git + ["rev-parse", "HEAD"], expect_stdout=args.commit))
    if ready:
        step("registration-is-ancestor", git + ["merge-base", "--is-ancestor", REGISTRATION, args.commit])
        step("registration-parent-is-baseline", git + ["rev-parse", REGISTRATION + "^"], expect_stdout=BASELINE)
        step("upstream-files-unchanged", git + ["diff", "--name-status", BASELINE, args.commit, "--", ".", f":(exclude){HOME}"], expect_stdout="")
        step("registration-unchanged", git + ["diff", "--name-status", REGISTRATION, args.commit, "--", HOME + "/REGISTRATION.md"], expect_stdout="")
        before = [sha256(p) for p in inputs]
        step("verify-release", release + ["--decisions-out", os.path.join(evidence, "decisions.jsonl")], save="release_report.json")
        step("verify-release-again", release, save="release_report_second.json")
        step("controls", python + [os.path.join(work, "controls.py"), "--repo", checkout, "--out", os.path.join(evidence, "controls.json")])
        step("sensitivity", python + [os.path.join(work, "sensitivity.py"), "--repo", checkout, "--out", os.path.join(evidence, "sensitivity.json")])
        step("source-inspection", python + [os.path.join(work, "source_inspection.py"), "--repo", checkout, "--out", os.path.join(evidence, "source_inspection.json")])
        step("tests", python + [os.path.join(work, "test_verifier.py"), "-v"])
        step("checkout-still-clean", git + ["status", "--porcelain", "--ignored"], expect_stdout="")

        comparisons = {"release_report_second.json equals release_report.json":
                       sha256(os.path.join(evidence, "release_report.json")) == sha256(os.path.join(evidence, "release_report_second.json")),
                       "inputs unchanged by the replay": before == [sha256(p) for p in inputs]}
        for name in DETERMINISTIC:
            mine, committed = os.path.join(evidence, name), os.path.join(work, "results", name)
            comparisons[f"{name} equals the committed result"] = (os.path.exists(mine) and os.path.exists(committed)
                                                                  and sha256(mine) == sha256(committed))
        candidate_files = {n: sha256(os.path.join(work, n)) for n in sorted(os.listdir(work)) if os.path.isfile(os.path.join(work, n))}
    else:
        before, comparisons, candidate_files = [], {"checkout available": False}, {}

    passed = all(s["result"] == "PASS" for s in steps) and all(comparisons.values())
    record = {
        "schema": "rlt-tot-001a/replay/1", "role": args.role, "candidateCommit": args.commit, "source": args.source,
        "registrationCommit": REGISTRATION, "baselineCommit": BASELINE, "result": "PASS" if passed else "FAIL",
        "finalAcceptance": "NOT DECIDED BY THIS SCRIPT",
        "inputsSha256": dict(zip(("eval/gate.jsonl", "eval/reference_scores.jsonl"), before)),
        "candidateFilesSha256": candidate_files, "comparisons": comparisons, "steps": steps,
        "environment": {"python": sys.version, "implementation": platform.python_implementation(), "platform": platform.platform(),
                        "machine": platform.machine(),
                        "git": subprocess.run(["git", "--version"], stdout=subprocess.PIPE).stdout.decode().strip()},
    }
    with open(os.path.join(evidence, "replay.json"), "w") as handle:
        handle.write(json.dumps(record, indent=1, sort_keys=True) + "\n")

    names = sorted(os.path.relpath(os.path.join(d, f), evidence) for d, _, files in os.walk(evidence) for f in files)
    with open(os.path.join(evidence, "MANIFEST.sha256"), "w") as handle:
        for name in names:
            handle.write(f"{sha256(os.path.join(evidence, name))}  {name}\n")
    archive = os.path.join(out, f"RLT-TOT-001A-{args.role}-evidence.tar.gz")
    with open(archive, "wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as packed, \
            tarfile.open(fileobj=packed, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(names + ["MANIFEST.sha256"]):
            info = tar.gettarinfo(os.path.join(evidence, name), "evidence/" + name)
            info.uid = info.gid = info.mtime = 0
            info.uname = info.gname = ""
            info.mode = 0o644
            with open(os.path.join(evidence, name), "rb") as handle:
                tar.addfile(info, handle)
    with open(archive + ".sha256", "w") as handle:
        handle.write(f"{sha256(archive)}  {os.path.basename(archive)}\n")
    for name, equal in comparisons.items():
        print(("PASS  " if equal else "FAIL  ") + name)
    print(f"{record['result']}  {args.role} replay of {args.commit}\n{sha256(archive)}  {archive}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

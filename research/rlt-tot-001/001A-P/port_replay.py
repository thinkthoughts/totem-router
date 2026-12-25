#!/usr/bin/env python3
"""P08: fresh-clone replay of the upstream port, producing a sealed evidence archive.

  python3 -I port_replay.py --out NEW_DIR --role ROLE [--source URL]

Run it from a checkout of the review branch. It clones the port candidate pinned below, runs every step, keeps each
command, output and exit status, and compares the deterministic results with those committed in results/. Needs Python
3.10+ and git. The clone is the only network use. Exit status 0 means every step and comparison passed.
"""
import argparse
import datetime
import gzip
import hashlib
import io
import json
import os
import platform
import subprocess
import sys
import tarfile

CANDIDATE = "ac5f9af6135a7ac6041c0271fe8dda1db57b90c4"
BASE = "f4e9340056248211720ab7f95a0ce16f42d3ab8a"
BRANCH = "rlt-tot-001a-pr"
FILES = "README.md\neval/test_verify_reference.py\neval/verify_reference.py"
BLOBS = {"eval/gate.jsonl": "02224e6718a05d81b49d32e36a1ea8c66cac95f3", "eval/reference_scores.jsonl": "612067156c49a97e159f42afcf3c1c7d801865b2"}
SHA256 = {"eval/gate.jsonl": "fc716f54e45caa15593d39ae113959b86294f55ae25c22c7eb71ac1944f38725",
          "eval/reference_scores.jsonl": "1a3ce42bacb0a115db8913bd32afcdfc380fee52957c7a4afc1e187d5f3ec82a"}
RESULTS = ("release_report.json", "port_controls.json", "port_sensitivity.json", "port.diff")
HERE = os.path.dirname(os.path.abspath(__file__))
# Fails on any network event, any subprocess, or any import from outside the standard library.
GUARD = """import runpy, sys
def audit(event, args):
    if event.startswith("socket.") or event in ("subprocess.Popen", "os.system"):
        raise RuntimeError("blocked: " + event)
    if event == "import" and args[0].split(".")[0] not in sys.stdlib_module_names:
        raise RuntimeError("blocked import: " + args[0])
sys.addaudithook(audit)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, help="directory to create")
    parser.add_argument("--role", required=True, choices=("developer", "independent"))
    parser.add_argument("--source", default="https://github.com/thinkthoughts/totem-router")
    args = parser.parse_args()
    out = os.path.abspath(args.out)
    os.makedirs(out)  # refuses to reuse a directory
    evidence, checkout, export = (os.path.join(out, n) for n in ("evidence", "checkout", "export"))
    os.makedirs(os.path.join(evidence, "logs"))
    steps, comparisons = [], {}

    def now():
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def step(name, command, stdout=None, save=None, cwd=None):
        """Passes on exit 0 and, if `stdout` is given, that exact output."""
        started = now()
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, cwd=cwd)
        prefix = os.path.join(evidence, "logs", f"{len(steps) + 1:02d}-{name}")
        for path, data in ((prefix + ".stdout", done.stdout), (prefix + ".stderr", done.stderr)) + (
                ((os.path.join(evidence, save), done.stdout),) if save else ()):
            with open(path, "wb") as handle:
                handle.write(data)
        ok = done.returncode == 0 and (stdout is None or done.stdout.decode().strip() == stdout)
        steps.append({"step": name, "command": [c.replace(out, "$OUT").replace(HERE, "$TOOLS") for c in command], "started": started,
                      "finished": now(), "exit": done.returncode, "result": "PASS" if ok else "FAIL"})
        print(f"{steps[-1]['result']}  {name}", flush=True)
        return done.stdout if ok else None

    git, python = ["git", "-C", checkout], [sys.executable, "-I"]
    ready = (step("clone", ["git", "-c", "core.autocrlf=false", "clone", "--quiet", "--no-checkout", args.source, checkout]) is not None
             and step("checkout", git + ["-c", "core.autocrlf=false", "-c", "advice.detachedHead=false", "checkout", "--quiet", "--detach", CANDIDATE]) is not None
             and step("head-is-candidate", git + ["rev-parse", "HEAD"], CANDIDATE) is not None)
    if ready:
        # P01
        step("on-pr-branch", git + ["merge-base", "--is-ancestor", CANDIDATE, "origin/" + BRANCH])
        step("parent-is-base", git + ["rev-list", "--parents", "-n", "1", CANDIDATE], f"{CANDIDATE} {BASE}")
        step("only-three-files", git + ["diff", "--name-only", BASE, CANDIDATE], FILES)
        step("readme-only-adds", git + ["diff", "--numstat", BASE, CANDIDATE, "--", "README.md"], "16\t0\tREADME.md")
        step("diff", git + ["-c", "core.abbrev=40", "diff", "--no-color", "--no-ext-diff", BASE, CANDIDATE], save="port.diff")
        for path, blob in BLOBS.items():
            step("blob-" + os.path.basename(path), git + ["rev-parse", f"{CANDIDATE}:{path}"], blob)
        # P02, P03, P06: from an exported source tree that has no .git directory
        os.makedirs(export)
        exported = step("export", git + ["archive", "--format=tar", CANDIDATE])
        if exported is not None:
            with tarfile.open(fileobj=io.BytesIO(exported)) as tar:
                for member in tar.getmembers():
                    if member.isfile() and not member.name.startswith("/") and ".." not in member.name.split("/"):
                        path = os.path.join(export, member.name)
                        os.makedirs(os.path.dirname(path), exist_ok=True)
                        with open(path, "wb") as handle:
                            handle.write(tar.extractfile(member).read())
            os.remove(os.path.join(evidence, "logs", f"{len(steps):02d}-export.stdout"))  # reproducible from the commit
        guard = os.path.join(out, "guard.py")
        with open(guard, "w") as handle:
            handle.write(GUARD)
        script = os.path.join("eval", "verify_reference.py")
        step("verify-export-guarded", python + [guard, os.path.join(export, script)], save="release_report.json", cwd=out)
        with open(os.path.join(evidence, "release_report.json"), encoding="utf-8") as handle:
            text = handle.read()
        step("verify-clone", python + [os.path.join(checkout, script)], text.strip())
        step("verify-documented-command", [sys.executable, script], text.strip(), cwd=export)
        step("tests-export", python + [os.path.join(export, "eval", "test_verify_reference.py"), "-v"])
        # P04, P05, P07
        for name in ("port_controls", "port_sensitivity"):
            step(name, python + [os.path.join(HERE, name + ".py"), "--port", checkout, "--out", os.path.join(evidence, name + ".json")])
        step("checkout-still-clean", git + ["status", "--porcelain"], "")
        for path, expected in SHA256.items():
            comparisons[f"{path} has the registered SHA-256"] = sha256(os.path.join(checkout, path)) == expected
        for name in RESULTS:
            mine, committed = os.path.join(evidence, name), os.path.join(HERE, "results", name)
            comparisons[f"{name} equals the committed result"] = os.path.exists(mine) and sha256(mine) == sha256(committed)
    else:
        comparisons["checkout available"] = False

    passed = all(s["result"] == "PASS" for s in steps) and all(comparisons.values())
    record = {
        "schema": "rlt-tot-001a-p/replay/1", "role": args.role, "result": "PASS" if passed else "FAIL", "finalAcceptance": "NOT DECIDED BY THIS SCRIPT",
        "candidateCommit": CANDIDATE, "baseCommit": BASE, "source": args.source, "inputsSha256": SHA256, "comparisons": comparisons, "steps": steps,
        "toolsSha256": {n: sha256(os.path.join(HERE, n)) for n in ("port_controls.py", "port_sensitivity.py", "port_replay.py")},
        "acceptedToolsSha256": {n: sha256(os.path.join(HERE, "..", "001A", n)) for n in ("controls.py", "reviewer_bc.py")},
        "environment": {"python": sys.version, "platform": platform.platform(), "machine": platform.machine(),
                        "git": subprocess.run(["git", "--version"], stdout=subprocess.PIPE).stdout.decode().strip()},
    }
    with open(os.path.join(evidence, "replay.json"), "w") as handle:
        handle.write(json.dumps(record, indent=1, sort_keys=True) + "\n")
    names = sorted(os.path.relpath(os.path.join(d, f), evidence) for d, _, files in os.walk(evidence) for f in files)
    with open(os.path.join(evidence, "MANIFEST.sha256"), "w") as handle:
        handle.writelines(f"{sha256(os.path.join(evidence, n))}  {n}\n" for n in names)
    archive = os.path.join(out, f"RLT-TOT-001A-P-{args.role}-evidence.tar.gz")
    with open(archive, "wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as packed, \
            tarfile.open(fileobj=packed, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(names + ["MANIFEST.sha256"]):
            info = tarfile.TarInfo("evidence/" + name)
            info.size, info.mode = os.path.getsize(os.path.join(evidence, name)), 0o644
            with open(os.path.join(evidence, name), "rb") as handle:
                tar.addfile(info, handle)
    with open(archive + ".sha256", "w") as handle:
        handle.write(f"{sha256(archive)}  {os.path.basename(archive)}\n")
    for name, equal in comparisons.items():
        print(("PASS  " if equal else "FAIL  ") + name)
    print(f"{record['result']}  {args.role} replay of port candidate {CANDIDATE}\n{sha256(archive)}  {archive}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

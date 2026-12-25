#!/usr/bin/env python3
"""A10 / H01 / H02: inspects the baseline source for what the loader and evaluator enforce.

  python3 -I source_inspection.py --repo REPO [--out source_inspection.json]

Reads files from the baseline commit, never the working tree. It parses them; the only upstream code it runs is the
scoring arithmetic of eval/run_eval.py, lifted from its syntax tree and fed plain dictionaries. No model, no ML
imports, no network. Exit status 1 means an observation differs from the one recorded in EXPECTED.
"""
import argparse
import ast
import io
import json
import re
import subprocess
import sys
import types

BASELINE = "7bff03da29a65b46c5eefbcccb72b55fff4710d1"
BASE_REVISION = "b968826d9c46dd6066d109eabc6255188de91218"
ADAPTER_SHA256 = "d1d89b917de9099af00fbd891b2775bb76e9606a4bc000ca32bffc4fc7d2dfae"


def show(repo, path):
    return subprocess.run(["git", "-C", repo, "show", f"{BASELINE}:{path}"], check=True, stdout=subprocess.PIPE).stdout.decode()


def download_calls(path, source):
    """Every from_pretrained / hf_hub_download call and whether it passes a revision."""
    calls = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if name.endswith(("from_pretrained", "hf_hub_download")) and not name.startswith("model.save"):
                calls.append({"file": path, "line": node.lineno, "call": name, "source": ast.unparse(node.args[0]) if node.args else None,
                              "revisionArgument": any(k.arg == "revision" for k in node.keywords),
                              "forwardsUnknownKeywords": any(k.arg is None for k in node.keywords)})
    return sorted(calls, key=lambda c: c["line"])


class Evaluator:
    """The scoring statements of run_eval.py, executed on supplied decisions."""

    def __init__(self, source):
        tree = ast.parse(source)
        self.flips = next(n for n in tree.body if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "flips")
        self.reference = next(n for n in tree.body if isinstance(n, ast.If) and ast.unparse(n.test) == "a.reference")

    def run(self, decisions, reference_rows):
        text = "".join(json.dumps(r) + "\n" for r in reference_rows)
        scope = {"json": json, "dec": decisions, "summary": {}, "router": types.SimpleNamespace(margin=0.0),
                 "a": types.SimpleNamespace(reference="reference"), "open": lambda _: io.StringIO(text)}
        for node in (self.flips, self.reference):
            exec(compile(ast.Module([node], []), "run_eval.py", "exec"), scope)
        return {"flips": scope["flips"], "matchesReference": scope["summary"]["matchesReference"]}


def inspect(repo):
    listing = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", BASELINE], check=True, stdout=subprocess.PIPE)
    python = {p: show(repo, p) for p in listing.stdout.decode().split("\n") if p.endswith(".py")}
    calls = [c for path, source in sorted(python.items()) for c in download_calls(path, source)]
    code = "\n".join(python.values())
    run_eval = python["eval/run_eval.py"]
    config = json.loads(show(repo, "model-card/adapter_config.json"))

    evaluator = Evaluator(run_eval)
    row = {"key": "A/fwd", "scores": [0.0, 1.0], "order": ["a"]}
    mate = {**row, "key": "A/rev"}
    contradicting = {**row, "scores": [1.0, 0.0]}
    both = {"A/fwd": "a", "A/rev": "a"}
    behaviour = {
        "completeReference": evaluator.run(both, [row, mate]),
        "oneReferenceRowMissing": evaluator.run(both, [row]),
        "referenceEmpty": evaluator.run(both, []),
        "unknownReferenceRowAdded": evaluator.run(both, [row, mate, {**row, "key": "Z/fwd"}]),
        "duplicateRowLastOneWins": evaluator.run(both, [contradicting, row, mate]),
        "reverseMateMissingFromGate": evaluator.run({"A/fwd": "a"}, [row]),
    }
    return {
        "schema": "rlt-tot-001a/source-inspection/1", "baselineCommit": BASELINE,
        "downloadCalls": calls,
        "summary": {
            "downloadCalls": len(calls),
            "callsPassingRevision": sum(c["revisionArgument"] or c["forwardsUnknownKeywords"] for c in calls),
            "publishedBaseRevisionInCode": BASE_REVISION in code,
            "publishedAdapterDigestInCode": ADAPTER_SHA256 in code,
            "filesUsingHashlib": sorted(p for p, s in python.items() if re.search(r"\bhashlib\b", s)),
            "adapterConfigRevision": config.get("revision"),
            "evaluatorExitsNonzeroOnMismatch": bool(re.search(r"sys\.exit|SystemExit|\bassert\b", run_eval)),
        },
        "evaluatorBehaviour": behaviour,
    }


EXPECTED_SUMMARY = {
    "downloadCalls": 13, "callsPassingRevision": 0, "publishedBaseRevisionInCode": False, "publishedAdapterDigestInCode": False,
    "filesUsingHashlib": ["serve/merge_adapter.py"], "adapterConfigRevision": None, "evaluatorExitsNonzeroOnMismatch": False,
}
EXPECTED_BEHAVIOUR = {
    "completeReference": {"flips": 0, "matchesReference": "2/2"},
    "oneReferenceRowMissing": {"flips": 0, "matchesReference": "1/1"},
    "referenceEmpty": {"flips": 0, "matchesReference": "0/0"},
    "unknownReferenceRowAdded": {"flips": 0, "matchesReference": "2/2"},
    "duplicateRowLastOneWins": {"flips": 0, "matchesReference": "2/2"},
    "reverseMateMissingFromGate": {"flips": 0, "matchesReference": "1/1"},
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    report = inspect(args.repo)
    text = json.dumps(report, sort_keys=True, indent=1) + "\n"
    if args.out:
        with open(args.out, "w") as handle:
            handle.write(text)
    else:
        print(text, end="")
    agrees = report["summary"] == EXPECTED_SUMMARY and report["evaluatorBehaviour"] == EXPECTED_BEHAVIOUR
    print("source inspection " + ("matches" if agrees else "DIFFERS FROM") + " the recorded observations", file=sys.stderr)
    return 0 if agrees else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""RLT-TOT-001A: model-independent verifier for the Totem Router benchmark and its stored reference logits.

Python 3.10+ standard library only. It imports nothing from Totem Router, loads no model and opens no network
connection. `--mode release` also runs the local `git` program, purely to read raw objects: every object is
re-hashed here, so git is a transport and not a trusted party.

  release   python3 -I verify_router_evidence.py --mode release --repo REPO --gate GATE --reference REF
            Checks the frozen commit and blobs, the exact input bytes, the structure, and the registered result.
  fixture   python3 -I verify_router_evidence.py --mode fixture --gate GATE --reference REF [--expect-baseline]
            Evaluates synthetic or altered evidence. Never claims release authenticity or baseline acceptance.

The JSON report on stdout is deterministic. `semanticSha256` digests its `semantic` member.

Exit status (the first that applies):
  0  every check required by the mode passed
  2  usage error, or an input file could not be read
  3  release mode: provenance or pinned-input integrity failed
  4  the evidence is structurally invalid; no metrics are reported
  5  the evidence is valid but differs from the registered baseline (release mode, or --expect-baseline)
"""
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys

REPORT_SCHEMA = "rlt-tot-001a/report/1"
EXIT_OK, EXIT_USAGE, EXIT_INTEGRITY, EXIT_STRUCTURE, EXIT_BASELINE = 0, 2, 3, 4, 5

# --- Frozen by REGISTRATION.md (sections 2 and 3) ---------------------------------------------------------------
BASELINE_COMMIT = "7bff03da29a65b46c5eefbcccb72b55fff4710d1"
INVENTORY = {
    "README.md": "3b7baa0c7b9378a4c08f4a1a06c6ee5eadf6c0ff",
    "LICENSE": "d645695673349e3947e8e5ae42332d0ac3164cd7",
    "eval/gate.jsonl": "02224e6718a05d81b49d32e36a1ea8c66cac95f3",
    "eval/reference_scores.jsonl": "612067156c49a97e159f42afcf3c1c7d801865b2",
    "eval/run_eval.py": "0c6c04462cdfdfa11d8d29f0d7768d5a45bb4b9a",
    "totem_router/encoding.py": "3540c9150d6ac34dfd2661a14f38788f57b1f956",
    "totem_router/router.py": "fdd0ffc4d6f6756ca3f91afc477c4fc08222ef4f",
    "pyproject.toml": "aa3bd6bb5fa5cd38697033f5c9a986bb8efda1c3",
}
GATE_PATH, REFERENCE_PATH = "eval/gate.jsonl", "eval/reference_scores.jsonl"
BASELINE = {
    "gateRows": 466, "referenceRows": 466, "completePairs": 233, "correct": 464, "wrong": 0, "missed": 2,
    "flips": 0, "missedKeys": ["U029/fwd", "U029/rev"], "wrongKeys": [],
}
# SHA-256 of the same blobs, recorded by the developer after registration (the registration pins Git IDs only).
DEVELOPER_SHA256 = {
    GATE_PATH: "fc716f54e45caa15593d39ae113959b86294f55ae25c22c7eb71ac1944f38725",
    REFERENCE_PATH: "1a3ce42bacb0a115db8913bd32afcdfc380fee52957c7a4afc1e187d5f3ec82a",
}

KINDS = ("orchestrator", "specialist")
MAX_CANDIDATES = 64
MARGIN = 0
NONE, ABSTAIN = "NONE", "?"
RESERVED_IDS = (NONE, ABSTAIN)
KNOWN_MEMBERS = {
    "gate": {"key", "set", "cat", "kind", "task", "candidates", "ok"},
    "candidate": {"id", "name", "capabilities", "sharedContext"},
    "reference": {"key", "scores", "order", "ms", "tokens"},
}
MAX_DEPTH = 32
MAX_INT_DIGITS = 400  # beyond binary64 range; also keeps behaviour equal across Python versions

NOT_ESTABLISHED = [
    "that the stored logits were produced by the published base model and adapter",
    "that the published weights match the author-declared digests",
    "that the answer key is right, or independent of the training data",
    "generalization, authorization safety, latency or service reliability",
]


# --- Findings ---------------------------------------------------------------------------------------------------
class Findings:
    def __init__(self):
        self.items = []

    def add(self, code, message, file=None, line=None, key=None):
        self.items.append({"code": code, "file": file, "line": line, "key": key, "message": message})

    def codes(self):
        return sorted({f["code"] for f in self.items})


# --- Strict JSON Lines ------------------------------------------------------------------------------------------
class Refused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def _members(pairs):
    out = {}
    for name, value in pairs:
        if name in out:
            raise Refused("JSON_DUPLICATE_MEMBER", "object repeats member " + json.dumps(name))
        out[name] = value
    return out


def _constant(token):
    raise Refused("NUMBER_NOT_FINITE", "non-JSON number " + token)


def _float(token):
    value = float(token)
    if not math.isfinite(value):
        raise Refused("NUMBER_NOT_FINITE", "number outside the finite binary64 range")
    return value


def _int(token):
    if len(token) > MAX_INT_DIGITS:
        raise Refused("NUMBER_NOT_FINITE", "number outside the finite binary64 range")
    return int(token)


def _check_depth(value):
    level = [value]
    for _ in range(MAX_DEPTH):
        level = [child for node in level if isinstance(node, (dict, list))
                 for child in (node.values() if isinstance(node, dict) else node)]
        if not level:
            return
    raise Refused("JSON_MALFORMED", "nesting is too deep")


def parse_row(raw):
    """One JSONL line to a dict, or Refused. Messages avoid library text so reports match across Python versions."""
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise Refused("JSON_MALFORMED", "line is not valid UTF-8") from None
    if not text.strip(" \t\r"):
        raise Refused("JSON_MALFORMED", "line is blank")
    try:
        row = json.loads(text, object_pairs_hook=_members, parse_constant=_constant, parse_float=_float, parse_int=_int)
    except RecursionError:
        raise Refused("JSON_MALFORMED", "nesting is too deep") from None
    except ValueError:
        raise Refused("JSON_MALFORMED", "line is not one valid JSON value") from None
    _check_depth(row)
    if not isinstance(row, dict):
        raise Refused("JSON_NOT_OBJECT", "line is not a JSON object")
    return row


def read_rows(data, file, findings):
    """Returns ([(line number, row)], every line parsed?). Lines end at LF only, never at U+2028 and similar."""
    lines = data.split(b"\n")
    if lines[-1] == b"":
        lines.pop()
    if not lines:
        findings.add("FILE_EMPTY", "file holds no rows", file)
        return [], False
    rows, complete = [], True
    for number, raw in enumerate(lines, 1):
        try:
            rows.append((number, parse_row(raw)))
        except Refused as refusal:
            complete = False
            findings.add(refusal.code, refusal.message, file, number)
    return rows, complete


def same(a, b):
    """JSON equality that keeps 1, 1.0 and true apart."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def is_text(value):
    return isinstance(value, str)


def is_text_list(value):
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def is_score(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


# --- Gate rows (A03) --------------------------------------------------------------------------------------------
def pair_key(key):
    """'<base>/fwd' or '<base>/rev' to (base, direction), else None."""
    if not is_text(key) or key[-4:] not in ("/fwd", "/rev") or len(key) < 5:
        return None
    return key[:-4], key[-3:]


def check_gate_row(row):
    """Every schema problem in one gate row, as (code, message)."""
    problems = []
    if row.get("kind") not in KINDS:
        problems.append(("GATE_KIND", "kind must be orchestrator or specialist"))
    if not is_text(row.get("task")) or not row["task"].strip():
        problems.append(("GATE_TASK", "task must be a nonempty string"))
    for name in ("set", "cat"):
        if name in row and not is_text(row[name]):
            problems.append(("GATE_METADATA", name + " must be a string when present"))

    roster = row.get("candidates")
    if not isinstance(roster, list) or not 1 <= len(roster) <= MAX_CANDIDATES:
        return problems + [("GATE_ROSTER_SIZE", f"candidates must be a list of 1 to {MAX_CANDIDATES} agents")]
    for position, agent in enumerate(roster, 1):
        if not isinstance(agent, dict):
            problems.append(("GATE_CANDIDATE", f"candidate {position} is not an object"))
            continue
        bad = [name for name, ok in (
            ("id", is_text(agent.get("id")) and agent.get("id") != ""),
            ("name", is_text(agent.get("name"))),
            ("capabilities", is_text_list(agent.get("capabilities"))),
            ("sharedContext", "sharedContext" not in agent or is_text(agent["sharedContext"])),
        ) if not ok]
        if bad:
            problems.append(("GATE_CANDIDATE", f"candidate {position} has a missing or mistyped " + ", ".join(bad)))
    if any(code == "GATE_CANDIDATE" for code, _ in problems):
        return problems

    ids = [agent["id"] for agent in roster]
    if len(set(ids)) != len(ids):
        problems.append(("GATE_ID_DUPLICATE", "candidate IDs repeat"))
    if any(i in RESERVED_IDS for i in ids):
        problems.append(("GATE_ID_RESERVED", "a candidate ID equals the reserved value NONE or ?"))

    answer = row.get("ok")
    if not is_text_list(answer) or not answer:
        problems.append(("GATE_ANSWER", "ok must be a nonempty list of strings"))
    elif len(set(answer)) != len(answer):
        problems.append(("GATE_ANSWER", "ok repeats an ID"))
    elif NONE in answer:
        if len(answer) > 1:
            problems.append(("GATE_ANSWER", "ok mixes NONE with candidate IDs"))
    elif not set(answer) <= set(ids):
        problems.append(("GATE_ANSWER", "ok names an ID outside the roster"))
    return problems


# --- Reference rows (A04) ---------------------------------------------------------------------------------------
def canonical_ids(roster):
    """Documented order: sorted capabilities, shared context, name, ID (code point order)."""
    return [agent["id"] for agent in sorted(roster, key=lambda agent: (
        sorted(agent["capabilities"]), agent.get("sharedContext", ""), agent["name"], agent["id"]))]


def check_reference_row(row, roster):
    problems = []
    ids = [agent["id"] for agent in roster]
    order = row.get("order")
    if not is_text_list(order):
        problems.append(("REF_ORDER", "order must be a list of candidate IDs"))
    elif sorted(order) != sorted(ids):
        detail = [text for text, hit in (("repeats an ID", len(set(order)) != len(order)),
                                         ("omits an ID", set(ids) - set(order)),
                                         ("adds an ID", set(order) - set(ids))) if hit]
        problems.append(("REF_ORDER", "order " + ", ".join(detail)))
    elif order != canonical_ids(roster):
        problems.append(("REF_ORDER_NOT_CANONICAL", "order is a permutation of the roster but not the canonical sort"))

    scores = row.get("scores")
    if not isinstance(scores, list) or len(scores) != 1 + len(ids):
        problems.append(("REF_SCORE_SHAPE", f"scores must be a list of {1 + len(ids)} numbers"))
    if isinstance(scores, list) and not all(is_score(s) for s in scores):
        problems.append(("REF_SCORE_VALUE", "every score must be a finite number"))
    return problems


# --- Forward and reverse pairs (A05) ----------------------------------------------------------------------------
def check_pair(fwd, rev):
    problems = []
    names = (set(fwd) | set(rev)) - {"key", "candidates", "ok"}
    differing = sorted(n for n in names if n not in fwd or n not in rev or not same(fwd[n], rev[n]))
    if differing:
        problems.append(("PAIR_FIELD", "members differ between directions: " + json.dumps(differing)))
    if set(fwd["ok"]) != set(rev["ok"]):
        problems.append(("PAIR_ANSWER", "acceptable IDs differ between directions"))
    by_id = [{agent["id"]: agent for agent in row["candidates"]} for row in (fwd, rev)]
    if not same(*by_id):
        problems.append(("PAIR_CANDIDATE", "candidate objects differ between directions"))
    elif [a["id"] for a in rev["candidates"]] != [a["id"] for a in fwd["candidates"]][::-1]:
        problems.append(("PAIR_NOT_REVERSED", "the reverse roster is not the forward roster reversed"))
    return problems


# --- Whole-file structure ---------------------------------------------------------------------------------------
def index_rows(rows, file, prefix, findings):
    """Key to (line, row). Returns the index and whether every row had a usable key."""
    index, usable = {}, True
    for line, row in rows:
        key = row.get("key")
        if pair_key(key) is None:
            usable = False
            findings.add(prefix + "_KEY", "key must be a string ending in /fwd or /rev", file, line)
        elif key in index:
            findings.add(prefix + "_KEY_DUPLICATE", f"key already used on line {index[key][0]}", file, line, key)
        else:
            index[key] = (line, row)
    return index, usable


def check_structure(gate_data, reference_data, findings):
    """Returns (gate rows by key, reference rows by key, list of base keys) when valid, else None."""
    gate_rows, gate_complete = read_rows(gate_data, "gate", findings)
    ref_rows, ref_complete = read_rows(reference_data, "reference", findings)
    gate, gate_keyed = index_rows(gate_rows, "gate", "GATE", findings)
    ref, ref_keyed = index_rows(ref_rows, "reference", "REF", findings)

    sound = set()
    for key, (line, row) in gate.items():
        problems = check_gate_row(row)
        for code, message in problems:
            findings.add(code, message, "gate", line, key)
        if not problems:
            sound.add(key)

    # Coverage is only judged against a file whose rows could all be identified; the file is refused either way.
    if ref_complete and ref_keyed:
        for key, (line, _) in gate.items():
            if key not in ref:
                findings.add("REF_MISSING", "gate key has no reference row", "gate", line, key)
    if gate_complete and gate_keyed:
        for key, (line, _) in ref.items():
            if key not in gate:
                findings.add("REF_EXTRA", "reference key has no gate row", "reference", line, key)
    for key, (line, row) in ref.items():
        if key in sound:
            for code, message in check_reference_row(row, gate[key][1]["candidates"]):
                findings.add(code, message, "reference", line, key)

    bases = list(dict.fromkeys(pair_key(key)[0] for key in gate))
    for base in bases:
        present = [d for d in ("fwd", "rev") if f"{base}/{d}" in gate]
        if len(present) < 2:
            if gate_complete and gate_keyed:
                only = f"{base}/{present[0]}"
                findings.add("PAIR_INCOMPLETE", "the opposite direction is missing", "gate", gate[only][0], only)
        elif {f"{base}/fwd", f"{base}/rev"} <= sound:
            line, rev = gate[f"{base}/rev"]
            for code, message in check_pair(gate[f"{base}/fwd"][1], rev):
                findings.add(code, message, "gate", line, f"{base}/rev")
    if findings.items:
        return None
    return {k: v[1] for k, v in gate.items()}, {k: v[1] for k, v in ref.items()}, bases


# --- Decisions and scores (A06) ---------------------------------------------------------------------------------
def choose(scores):
    """0 to abstain, else the 1-based canonical position of the first maximal candidate."""
    best = 1
    for position in range(2, len(scores)):
        if scores[position] > scores[best]:
            best = position
    # With margin 0, `best - abstain <= 0` is exactly this comparison, without a subtraction that could overflow.
    return best if scores[best] > scores[0] else 0


def outcome(choice, acceptable):
    if choice in acceptable:
        return "correct"
    return "missed" if choice == NONE else "wrong"


def score(gate, ref, bases):
    decisions, ties = {}, []
    for key, row in gate.items():
        entry = ref[key]
        position = choose(entry["scores"])
        choice = entry["order"][position - 1] if position else NONE
        decisions[key] = (choice, outcome(choice, row["ok"]))
        if entry["scores"][1:].count(max(entry["scores"][1:])) > 1:
            ties.append(key)

    def tally(keys):
        results = [decisions[k][1] for k in keys]
        return {"rows": len(results), **{name: results.count(name) for name in ("correct", "wrong", "missed")}}

    groups = {}
    for key, row in gate.items():
        groups.setdefault((row.get("set"), row.get("cat")), []).append(key)
    flips = [b for b in bases if decisions[b + "/fwd"][0] != decisions[b + "/rev"][0]]
    logit_differences = [b for b in bases if ref[b + "/fwd"]["scores"] != ref[b + "/rev"]["scores"]]
    total = tally(gate)
    hundredths = (total["correct"] * 20000 + total["rows"]) // (2 * total["rows"])  # exact round-half-up
    return {
        "gateRows": len(gate), "referenceRows": len(ref), "completePairs": len(bases),
        "correct": total["correct"], "wrong": total["wrong"], "missed": total["missed"], "flips": len(flips),
        "accuracy": {"numerator": total["correct"], "denominator": total["rows"],
                     "percentRounded": f"{hundredths // 100}.{hundredths % 100:02d}"},
        "wrongKeys": sorted(k for k, d in decisions.items() if d[1] == "wrong"),
        "missedKeys": sorted(k for k, d in decisions.items() if d[1] == "missed"),
        "flippedPairs": sorted(flips),
        "pairsWithLogitDifferences": sorted(logit_differences),
        "rowsWithTiedTopCandidates": sorted(ties),
        "byCategory": [{"set": s, "category": c, **tally(keys)} for (s, c), keys in
                       sorted(groups.items(), key=lambda item: json.dumps(item[0]))],
        "byKind": {kind: tally([k for k, r in gate.items() if r["kind"] == kind]) for kind in KINDS},
        "decisionsSha256": hashlib.sha256(decision_lines(decisions)).hexdigest(),
    }, decisions


def decision_lines(decisions):
    """The --decisions-out file: one line per row in gate order."""
    return b"".join(json.dumps({"key": k, "choice": c, "outcome": o}).encode() + b"\n" for k, (c, o) in decisions.items())


def unrecognized_members(gate, ref):
    """Members outside the documented schema are accepted but surfaced; a misspelled sharedContext shows up here."""
    seen = {"gate": set().union(*gate.values()), "reference": set().union(*ref.values()),
            "candidate": set().union(*(agent for row in gate.values() for agent in row["candidates"]))}
    return {part: sorted(seen[part] - known) for part, known in KNOWN_MEMBERS.items()}


def compare_baseline(results):
    differences = {name: {"registered": expected, "observed": results[name]}
                   for name, expected in BASELINE.items() if results[name] != expected}
    return {"status": "MISMATCH" if differences else "MATCH", "differences": differences}


# --- Provenance (A01) -------------------------------------------------------------------------------------------
def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def git_object(repo, kind, object_id):
    """Read one object with git and re-hash it, so a wrong or replaced object is refused."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    try:
        data = subprocess.run(["git", "-C", repo, "cat-file", kind, object_id], env=env, check=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    except (OSError, subprocess.CalledProcessError):
        raise Refused("PROVENANCE_UNAVAILABLE", f"git could not supply {kind} {object_id}") from None
    if hashlib.sha1(b"%s %d\0" % (kind.encode(), len(data)) + data, usedforsecurity=False).hexdigest() != object_id:
        raise Refused("PROVENANCE_OBJECT", f"{kind} {object_id} does not hash to its ID")
    return data


def tree_entries(data):
    entries, at = {}, 0
    while at < len(data):
        end = data.index(b"\0", at)
        name = data[at:end].split(b" ", 1)[1].decode("utf-8", "surrogateescape")
        entries[name] = data[end + 1:end + 21].hex()
        at = end + 21
    return entries


def check_provenance(repo, inputs, findings):
    """Follow commit -> tree -> blob for the inventory, then compare the supplied inputs byte for byte."""
    verified = {}
    try:
        commit = git_object(repo, "commit", BASELINE_COMMIT)
        root = commit.split(b"\n", 1)[0].split(b" ")[1].decode("ascii")
        trees = {"": tree_entries(git_object(repo, "tree", root))}
        for path, expected in INVENTORY.items():
            folder, _, name = path.rpartition("/")
            if folder not in trees:
                trees[folder] = tree_entries(git_object(repo, "tree", trees[""].get(folder, "0" * 40)))
            if trees[folder].get(name) != expected:
                findings.add("PROVENANCE_INVENTORY", "path does not hold the registered blob at the baseline", path)
                continue
            verified[path] = hashlib.sha256(git_object(repo, "blob", expected)).hexdigest()
    except Refused as refusal:
        findings.add(refusal.code, refusal.message)
    for path, data in inputs.items():
        if blob_id(data) != INVENTORY[path] or hashlib.sha256(data).hexdigest() != DEVELOPER_SHA256[path]:
            findings.add("INPUT_NOT_PINNED", "supplied bytes differ from the frozen input", path)
    return {"baselineCommit": BASELINE_COMMIT, "verifiedBlobs": {p: {"gitBlob": INVENTORY[p], "sha256": s}
                                                                 for p, s in sorted(verified.items())}}


# --- Report -----------------------------------------------------------------------------------------------------
def verify(mode, gate_data, reference_data, repo=None, expect_baseline=False):
    """Returns (exit status, semantic report, decisions or None)."""
    release = mode == "release"
    semantic = {
        "mode": mode,
        "inputs": {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "gitBlob": blob_id(data)}
                   for name, data in (("gate", gate_data), ("reference", reference_data))},
        "scoring": {"margin": MARGIN, "abstain": "candidate maximum <= abstention score",
                    "tieBreak": "first maximum in canonical order"},
        "inference": "UNSUPPORTED",
        "notEstablished": NOT_ESTABLISHED,
    }
    integrity = Findings()
    if release:
        semantic["provenance"] = check_provenance(repo, {GATE_PATH: gate_data, REFERENCE_PATH: reference_data}, integrity)
        semantic["integrity"] = {"status": "FAIL" if integrity.items else "PASS", "findings": integrity.items}
        semantic["releaseAuthenticity"] = "REFUSED" if integrity.items else "INPUT_BYTES_MATCH_FROZEN_RELEASE"
    else:
        semantic["integrity"] = {"status": "NOT_ASSESSED", "findings": []}
        semantic["releaseAuthenticity"] = "NOT_CLAIMED"

    structure, results, decisions = Findings(), None, None
    evidence = check_structure(gate_data, reference_data, structure)
    semantic["structure"] = {"status": "INVALID" if evidence is None else "VALID", "codes": structure.codes(),
                             "findings": structure.items}
    if evidence is None:
        semantic["results"], semantic["baselineComparison"] = None, {"status": "NOT_EVALUATED", "differences": {}}
    else:
        results, decisions = score(*evidence)
        semantic["structure"]["unrecognizedMembers"] = unrecognized_members(*evidence[:2])
        semantic["results"], semantic["baselineComparison"] = results, compare_baseline(results)

    if integrity.items:
        status, verdict = EXIT_INTEGRITY, "REFUSED_INTEGRITY"
    elif evidence is None:
        status, verdict = EXIT_STRUCTURE, "REFUSED_STRUCTURE"
    elif (release or expect_baseline) and semantic["baselineComparison"]["status"] != "MATCH":
        status, verdict = EXIT_BASELINE, "BASELINE_MISMATCH"
    else:
        status, verdict = EXIT_OK, "RELEASE_EVIDENCE_CONSISTENT" if release else "FIXTURE_EVALUATED"
    semantic["verdict"], semantic["exitStatus"] = verdict, status
    return status, semantic, decisions


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", required=True, choices=("release", "fixture"))
    parser.add_argument("--gate", required=True)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--repo", help="release mode: a clone holding the baseline commit")
    parser.add_argument("--expect-baseline", action="store_true", help="fixture mode: exit 5 on a baseline mismatch")
    parser.add_argument("--decisions-out", help="also write one JSON line per decision")
    args = parser.parse_args(argv)
    if args.mode == "release" and not args.repo:
        parser.error("release mode needs --repo")
    if args.mode == "fixture" and args.repo:
        parser.error("fixture mode does not take --repo")
    data = []
    for path in (args.gate, args.reference):
        try:
            with open(path, "rb") as handle:
                data.append(handle.read())
        except OSError as error:
            print(f"cannot read {path!a}: {error.strerror}", file=sys.stderr)
            return EXIT_USAGE

    status, semantic, decisions = verify(args.mode, *data, repo=args.repo, expect_baseline=args.expect_baseline)
    if args.decisions_out and decisions is not None:
        with open(args.decisions_out, "wb") as handle:
            handle.write(decision_lines(decisions))
    compact = json.dumps(semantic, sort_keys=True, separators=(",", ":")).encode("ascii")
    report = {"schema": REPORT_SCHEMA, "semanticSha256": hashlib.sha256(compact).hexdigest(), "semantic": semantic}
    print(json.dumps(report, sort_keys=True, indent=2))
    reasons = sorted({f["code"] for part in ("integrity", "structure") for f in semantic[part]["findings"]})
    print(semantic["verdict"] + (": " + ", ".join(reasons) if reasons else ""), file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Automated tests for the RLT-TOT-001A verifier. Standard library only.

  python3 -I test_verifier.py -v
"""
import ast
import hashlib
import importlib.util
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
VERIFIER = os.path.join(HERE, "verify_router_evidence.py")
REGISTRATION_COMMIT = "7c1f7c3e2b91242121771b103f510aa9d637d6f7"


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.dont_write_bytecode = True
V, CONTROLS, INSPECTION = load("verify_router_evidence"), load("controls"), load("source_inspection")


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args], check=True, stdout=subprocess.PIPE).stdout


def baseline_file(path):
    return git("show", f"{V.BASELINE_COMMIT}:{path}")


class Released(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.paths = [os.path.join(cls.dir.name, n) for n in ("gate.jsonl", "reference.jsonl")]
        for path, name in zip(cls.paths, (V.GATE_PATH, V.REFERENCE_PATH)):
            with open(path, "wb") as handle:
                handle.write(baseline_file(name))

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def release(self, repo=REPO, env=None, launcher=(VERIFIER,)):
        return subprocess.run([sys.executable, "-I", *launcher, "--mode", "release", "--repo", repo, "--gate", self.paths[0],
                               "--reference", self.paths[1]], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)

    # A07
    def test_registered_result(self):
        done = self.release()
        report = json.loads(done.stdout)
        semantic, results = report["semantic"], report["semantic"]["results"]
        self.assertEqual((done.returncode, semantic["verdict"]), (0, "RELEASE_EVIDENCE_CONSISTENT"))
        self.assertEqual([results[k] for k in ("gateRows", "referenceRows", "completePairs", "correct", "wrong", "missed", "flips")],
                         [466, 466, 233, 464, 0, 2, 0])
        self.assertEqual(results["missedKeys"], ["U029/fwd", "U029/rev"])
        self.assertEqual(results["accuracy"], {"numerator": 464, "denominator": 466, "percentRounded": "99.57"})
        self.assertEqual(sum(c["rows"] for c in results["byCategory"]), 466)
        self.assertEqual(sum(c["correct"] for c in results["byCategory"]), 464)
        self.assertEqual(semantic["inference"], "UNSUPPORTED")

    def test_digest_covers_the_semantic_report(self):
        report = json.loads(self.release().stdout)
        compact = json.dumps(report["semantic"], sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(report["semanticSha256"], hashlib.sha256(compact).hexdigest())

    # A01
    def test_all_eight_blobs_verified(self):
        provenance = json.loads(self.release().stdout)["semantic"]["provenance"]
        self.assertEqual(set(provenance["verifiedBlobs"]), set(V.INVENTORY))
        self.assertEqual(len(V.INVENTORY), 8)
        for path, record in provenance["verifiedBlobs"].items():
            self.assertEqual(record["sha256"], hashlib.sha256(baseline_file(path)).hexdigest())

    def test_inventory_matches_registration_text(self):
        text = git("show", f"{REGISTRATION_COMMIT}:research/rlt-tot-001/001A/REGISTRATION.md").decode()
        rows = dict(line.strip("| ").split(" | ") for line in text.split("\n") if line.count("|") == 3 and len(line.split("|")[2].strip()) == 40)
        self.assertEqual(rows, V.INVENTORY)
        self.assertIn(V.BASELINE_COMMIT, text)

    def test_repository_without_the_baseline_is_refused(self):
        with tempfile.TemporaryDirectory() as empty:
            subprocess.run(["git", "init", "-q", empty], check=True)
            done = self.release(repo=empty)
        self.assertEqual(done.returncode, 3)
        self.assertEqual([f["code"] for f in json.loads(done.stdout)["semantic"]["integrity"]["findings"]], ["PROVENANCE_UNAVAILABLE"])

    def test_a_lying_git_is_refused(self):
        """git is only a transport: an altered object no longer hashes to its ID."""
        with tempfile.TemporaryDirectory() as shim:
            path = os.path.join(shim, "git")
            with open(path, "w") as handle:
                handle.write('#!/bin/sh\nPATH="$REAL_PATH" git "$@"\necho tampered\n')
            os.chmod(path, 0o755)
            done = self.release(env={"PATH": shim + ":" + os.environ["PATH"], "REAL_PATH": os.environ["PATH"]})
        self.assertEqual(done.returncode, 3)
        self.assertEqual([f["code"] for f in json.loads(done.stdout)["semantic"]["integrity"]["findings"]], ["PROVENANCE_OBJECT"])

    # A02
    def test_only_standard_library_imports(self):
        with open(VERIFIER) as handle:
            tree = ast.parse(handle.read())
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(names, {"argparse", "hashlib", "json", "math", "os", "subprocess", "sys"})
        calls = {ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
        self.assertFalse(calls & {"__import__", "exec", "eval", "compile", "importlib.import_module"})

    def test_runtime_uses_no_network_and_only_runs_git(self):
        hook = os.path.join(self.dir.name, "hook.py")
        with open(hook, "w") as handle:
            handle.write(f"""import runpy, sys
def audit(event, args):
    if event.startswith("socket."):
        raise RuntimeError("network use: " + event)
    if event == "subprocess.Popen" and list(args[1])[0] != "git":
        raise RuntimeError("unexpected program")
    if event == "import" and args[0].split(".")[0] not in sys.stdlib_module_names and args[0] != "__main__":
        raise RuntimeError("non-stdlib import: " + args[0])
sys.addaudithook(audit)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
""")
        self.assertEqual(self.release(launcher=(hook, VERIFIER)).returncode, 0)

    def test_usage_errors_exit_2(self):
        for extra in (["--mode", "release"], ["--mode", "fixture", "--repo", REPO], ["--mode", "other"], []):
            done = subprocess.run([sys.executable, "-I", VERIFIER, "--gate", self.paths[0], "--reference", self.paths[1], *extra],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual((done.returncode, done.stdout), (2, b""), extra)
        done = subprocess.run([sys.executable, "-I", VERIFIER, "--mode", "fixture", "--gate", "/nonexistent", "--reference", self.paths[1]],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((done.returncode, done.stdout), (2, b""))


class AgainstUpstream(unittest.TestCase):
    """The verifier restates the documented rules; here they are compared with the pinned upstream functions."""

    @classmethod
    def setUpClass(cls):
        tree = ast.parse(baseline_file("totem_router/encoding.py"))
        wanted = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("canonical", "decide")]
        cls.up = {}
        exec(compile(ast.Module(wanted, []), "encoding.py", "exec"), cls.up)

    def compare(self, roster, scores):
        self.assertEqual([roster[i]["id"] for i in self.up["canonical"](roster)], V.canonical_ids(roster))
        self.assertEqual(self.up["decide"](scores), V.choose(scores))

    def test_all_released_rows(self):
        gate = [json.loads(x) for x in baseline_file(V.GATE_PATH).splitlines()]
        ref = [json.loads(x) for x in baseline_file(V.REFERENCE_PATH).splitlines()]
        for row, entry in zip(gate, ref):
            self.compare(row["candidates"], entry["scores"])

    def test_both_directions_encode_to_one_prompt(self):
        """FINDINGS.md F03: after the canonical sort, forward and reverse rows hold the same model input."""
        prompts = {}
        for line in baseline_file(V.GATE_PATH).splitlines():
            row = json.loads(line)
            agents = [row["candidates"][i] for i in self.up["canonical"](row["candidates"])]
            rows = [[a["name"], a["capabilities"], a.get("sharedContext", "")] for a in agents]
            prompts.setdefault(row["key"][:-4], []).append(json.dumps([row["kind"], row["task"], rows]))
        self.assertEqual(len(prompts), 233)
        self.assertTrue(all(len(p) == 2 and p[0] == p[1] for p in prompts.values()))
        self.assertEqual(len({p[0] for p in prompts.values()}), 233)

    def test_random_rosters_with_many_ties(self):
        rng = random.Random(1746)
        words = ["", "a", "A", "b", "\u00e9", "\U0001f600", "a b"]
        for _ in range(5000):
            size = rng.randint(1, 64)
            roster = []
            for i in rng.sample(range(1000), size):
                agent = {"id": f"c{i}", "name": rng.choice(words), "capabilities": rng.choices(words, k=rng.randint(0, 3))}
                if rng.random() < 0.5:
                    agent["sharedContext"] = rng.choice(words)
                roster.append(agent)
            self.compare(roster, [rng.choice([-1, 0, 0.0, 0.5, 1, 1.5]) for _ in range(size + 1)])


class RegisteredControls(unittest.TestCase):
    def test_every_registered_control(self):
        report = CONTROLS.run_controls(REPO)
        self.assertLessEqual(set(CONTROLS.REGISTERED), set(report["controls"]))
        self.assertTrue(report["baselineInputsUnchanged"])
        for r in report["subcases"]:
            with self.subTest(control=r["control"], subcase=r["subcase"]):
                self.assertEqual(r["observed"], r["expected"])


class Boundary(unittest.TestCase):
    # A10
    def test_source_inspection(self):
        report = INSPECTION.inspect(REPO)
        self.assertEqual(report["summary"], INSPECTION.EXPECTED_SUMMARY)
        self.assertEqual(report["evaluatorBehaviour"], INSPECTION.EXPECTED_BEHAVIOUR)

    def test_upstream_files_and_registration_unchanged(self):
        self.assertEqual(git("diff", "--name-only", V.BASELINE_COMMIT, "--", ".", ":(exclude)research/rlt-tot-001/001A"), b"")
        self.assertEqual(git("diff", "--name-only", REGISTRATION_COMMIT, "--", "research/rlt-tot-001/001A/REGISTRATION.md"), b"")


if __name__ == "__main__":
    unittest.main()

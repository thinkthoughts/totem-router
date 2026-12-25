# RLT-TOT-001A independent acceptance (VPS)

Run by someone other than the developer, on a second machine, as an ordinary user. Needs git, Python 3.10+ and about 25 MB
of disk. The only network use is cloning from GitHub.

The candidate commit is named in `evidence/SEAL.md`, in the commit that follows it on `rlt-tot-001a`. Obtain it from the
developer separately as well, and confirm the two agree.

## Part A. Replay

```sh
CANDIDATE=<40-character candidate commit>
SRC=https://github.com/thinkthoughts/totem-router
mkdir -p ~/rlt-tot-001a && cd ~/rlt-tot-001a
git clone --quiet "$SRC" review
git -C review checkout --quiet --detach "$CANDIDATE"
git -C review rev-parse HEAD                      # must equal CANDIDATE
python3 -I review/research/rlt-tot-001/001A/replay.py \
  --source "$SRC" --commit "$CANDIDATE" --out "$PWD/independent" --role independent
echo "exit $?"                                    # must be 0
```

The script makes its own second clone and prints PASS or FAIL for each step. It needs an `--out` directory that does not
exist yet. The archive and its SHA-256 land in `independent/`. A non-zero exit is a result to keep: preserve the directory,
and use a new `--out` for any further attempt.

## Part B. Reconstruct the result without the developer's code

Write your own short calculation from section 3 of `REGISTRATION.md` and compare it with 464 correct, 0 wrong, 2 missed and
0 flips. This jq line is a quick cross-check only, since the developer wrote it too:

```sh
cd ~/rlt-tot-001a/review
git hash-object eval/gate.jsonl eval/reference_scores.jsonl   # compare with REGISTRATION.md section 2
jq -n --slurpfile g eval/gate.jsonl --slurpfile r eval/reference_scores.jsonl '
  ($r|map({key:.key,value:.})|from_entries) as $m
  | [$g[] | .ok as $ok | $m[.key] as $e | $e.scores as $s | ($s[1:]|max) as $b
     | (if $b > $s[0] then $e.order[($s[1:]|index($b))] else "NONE" end) as $c
     | if ($ok|index($c)) != null then "correct" elif $c=="NONE" then "missed" else "wrong" end]
  | group_by(.) | map({(.[0]):length}) | add'
```

## Part C. Reviewer challenge

Design your own altered inputs before reading `controls.py`, write down the expected outcome of each, then run them:

```sh
python3 -I research/rlt-tot-001/001A/verify_router_evidence.py --mode fixture --gate YOUR_GATE --reference YOUR_REFERENCE
```

Expect exit 4 with a fitting reason for invalid evidence, and exit 0 or 5 for valid evidence. Keep every input and output.

## Part D. Decide

1. Compare the inputs, `results/` hashes and candidate commit in your `replay.json` with the developer's.
2. Confirm or dispute each interpretation in `README.md` and each finding in `FINDINGS.md`.
3. Record PASS, FAIL or BLOCKED for each of A01–A10 with your archive's SHA-256. Any mandatory FAIL or BLOCKED prevents
   final acceptance. Model inference stays UNSUPPORTED.

Record the decision in a new file or commit, leaving the candidate and the developer evidence unchanged.

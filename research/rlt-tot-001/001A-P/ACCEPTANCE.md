# RLT-TOT-001A-P independent acceptance (VPS)

Run on a second machine as an ordinary user, with git, Python 3.10+ and about 25 MB of disk. Cloning is the only network use.

## 1. Replay

`TOOLS` is the review-branch commit named in `evidence/SEAL.md`.

```sh
TOOLS=<40-character tools commit>
CANDIDATE=ac5f9af6135a7ac6041c0271fe8dda1db57b90c4
mkdir -p ~/rlt-tot-001a-p && cd ~/rlt-tot-001a-p
git clone --quiet https://github.com/thinkthoughts/totem-router review
git -C review checkout --quiet --detach "$TOOLS"
python3 -I review/research/rlt-tot-001/001A-P/port_replay.py --out "$PWD/independent" --role independent
echo "exit $?"
```

Exit 0 means every step and comparison passed. The archive and its SHA-256 land in `independent/`. Keep a failed run's folder
as evidence and use a new `--out` for any further attempt.

## 2. Try it as an upstream user

```sh
cd ~/rlt-tot-001a-p/independent/checkout
git rev-parse HEAD                        # must equal CANDIDATE
python3 eval/verify_reference.py; echo "exit $?"
python3 eval/test_verify_reference.py
git diff f4e9340056248211720ab7f95a0ce16f42d3ab8a HEAD    # read the whole diff
```

## 3. Reviewer challenge

Write your own cases and expected outcomes before opening `port_controls.py` or the PR's tests. Fixtures:

```sh
python3 -I eval/verify_reference.py --fixture YOUR_GATE YOUR_REFERENCE
```

To present altered input as the release, copy `eval/` to a new folder, change a data file there and run that copy.

## 4. Decide

1. Compare `replay.json` with the developer's: candidate, base, input hashes, tool hashes and comparisons.
2. Approve or dispute each of the 7 intentional differences in `REVIEW.md`.
3. Read `PR.md` for accuracy and tone, and confirm the destination repository.
4. Record PASS, FAIL or BLOCKED for P01–P09 with your archive's SHA-256. Any mandatory FAIL or BLOCKED holds the submission.

Record the decision in a new commit on the review branch. Leave the candidate and the developer evidence unchanged.

# Prepared pull request

**Status: hold until the independent port review accepts candidate `ac5f9af6135a7ac6041c0271fe8dda1db57b90c4`.**

- Into: `brandontautuan/totem-router`, `main` (prepared against `f4e9340`; confirm the destination with the maintainer, and
  recheck `main` for newer commits before opening)
- From: `thinkthoughts/totem-router`, `rlt-tot-001a-pr`

## Title

Add a model-free check of the released reference scores

## Description

This adds `eval/verify_reference.py`, which checks `eval/gate.jsonl` and `eval/reference_scores.jsonl` in under a second with
only the Python standard library. Anyone without a GPU can confirm that the stored scores give the published counts:

```sh
python eval/verify_reference.py        # 466 rows: 464 correct, 0 wrong, 2 missed (U029), 0 flips
python eval/test_verify_reference.py
```

**Why:** `run_eval.py --reference` compares the keys the two files share, so a truncated reference file would lower the
denominator without an error. Your released files are complete and the published numbers are unaffected. The new check requires
full coverage, along with the released SHA-256 bytes, finite scores, valid answer keys, canonical candidate order and complete
forward/reverse pairs. It exits non-zero with a reason otherwise.

**What it shows:** the stored scores support the published counts. It does not run the model, so whether the weights produce
those scores is still a job for `run_eval.py`, which already loads pinned revisions thanks to #3.

**Notes for review**

- Three files: the script, its tests and a short README section. The router, training, serving and benchmark files are untouched.
- The tests load `totem_router/encoding.py` with `torch` stubbed and compare sorting, prompts and tie/abstain decisions, so
  they fail if the two drift apart. A null `sharedContext` counts as omitted, as in #2.
- Candidate ids `NONE` and `?` are refused in evidence files only, because the answer key and score list use them to mean
  "no agent fits". The router API is unchanged.
- The two rows of each pair encode to the same prompt after sorting. The script therefore also reports 233 distinct inputs,
  and the README section says so.
- The expected hashes and counts are constants, so a new benchmark release needs them updated.

Developed with AI assistance (Claude) and reviewed separately; the test evidence and review records are in
[the review branch](https://github.com/thinkthoughts/totem-router/tree/rlt-tot-001a-review/research/rlt-tot-001).

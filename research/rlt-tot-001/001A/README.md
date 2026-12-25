# RLT-TOT-001A: model-independent evidence verification for Totem Router

**Status:** developer candidate. The developer replay is recorded in `evidence/`; final acceptance needs an independent
second-machine replay ([ACCEPTANCE.md](ACCEPTANCE.md)).

The verifier reads the released benchmark (`eval/gate.jsonl`) and stored logits (`eval/reference_scores.jsonl`) and
answers three separate questions:

1. **Integrity:** are these the exact bytes frozen in [REGISTRATION.md](REGISTRATION.md)?
2. **Structure:** is every row, answer key, candidate order and forward/reverse pair valid and complete?
3. **Arithmetic:** what decisions and counts follow from the stored logits at margin 0?

At baseline `7bff03da` all three hold: 464 of 466 correct (99.57%, rounded), 0 wrong, 2 missed (`U029/fwd`, `U029/rev`),
0 flips. The result covers score agreement. Whether the published weights produce these logits is reserved for 001B.

## Run it

Needs Python 3.10+ and git. From the repository root:

```sh
D=research/rlt-tot-001/001A
python3 -I $D/verify_router_evidence.py --mode release --repo . --gate eval/gate.jsonl --reference eval/reference_scores.jsonl
python3 -I $D/test_verifier.py -v
```

`--mode fixture` evaluates synthetic or altered files. Its reports always say `releaseAuthenticity: NOT_CLAIMED`.

| Exit | Meaning |
|---:|---|
| 0 | Every check the mode requires passed |
| 2 | Usage error or unreadable input |
| 3 | Provenance or pinned-input integrity failed (release mode) |
| 4 | Evidence structurally invalid; metrics withheld |
| 5 | Valid evidence, different from the registered baseline (release mode, or `--expect-baseline`) |

## Files

| File | Role |
|---|---|
| `verify_router_evidence.py` | The standalone verifier |
| `controls.py` | Registered controls N01–N18 and P01–P08, plus extra X01 |
| `test_verifier.py` | Automated tests; runs all controls and compares sorting and decisions with the pinned upstream functions |
| `sensitivity.py` | Plants 40 defects in copies of the verifier and confirms the controls catch each one |
| `source_inspection.py` | A10: what the baseline loader and evaluator enforce |
| `replay.py` | Fresh-checkout replay that writes and seals an evidence archive |
| `results/` | Deterministic outputs that a replay must reproduce byte for byte |
| `REQUIREMENTS.md`, `FINDINGS.md`, `ACCEPTANCE.md` | Requirements matrix, findings, independent acceptance |
| `evidence/` | Sealed developer evidence, added in the commit after the candidate |

## Interpretations made during implementation

The registration left these points open. Each is a choice for the reviewer to confirm.

- **Provenance.** `git` supplies raw objects and the verifier re-hashes commit, trees and blobs itself. Git object IDs are
  SHA-1, so the SHA-256 of both inputs is pinned as well. Those SHA-256 pins were recorded by the developer after registration.
- **Undocumented members** are accepted, compared between pair directions, and listed in `unrecognizedMembers`. The release has none.
- **Optional members.** `set` and `cat` are optional strings. `ms` and `tokens` are informational and unvalidated.
- **Acceptable IDs** are compared between directions as sets. Repeats within one list are refused.
- **Reserved IDs** are exactly `NONE` and `?`; variants such as `none` are ordinary IDs.
- **Empty strings** are allowed in `name`, `capabilities` and `sharedContext`, as in the upstream validator. Empty IDs are refused.
- **Numbers** are read as IEEE binary64, as upstream does. Any number outside its finite range is refused, wherever it appears.
- **Lines** end at LF. A missing final newline is accepted; a blank line or nesting deeper than 32 is refused.
- **Coverage checks** need every row of the other file to be identifiable. Otherwise the file is refused for its unreadable row alone.

AI assistance: the implementation, tests and documents were produced by Claude (Anthropic) from Dan Hawkley's registration.

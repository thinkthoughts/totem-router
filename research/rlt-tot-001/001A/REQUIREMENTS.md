# RLT-TOT-001A requirements matrix

Statuses follow section 6 of the registration. **Developer** is the developer's own reproduction. **Independent** stays
BLOCKED until someone else replays the candidate on a second machine, so 001A is **pending final acceptance**.

| ID | Requirement | Developer | Independent | Evidence |
|---|---|---|---|---|
| A01 | Source provenance | PASS | BLOCKED | `results/release_report.json` (`provenance`, `inputs`); `replay.json` (`environment`); tests `test_all_eight_blobs_verified`, `test_inventory_matches_registration_text`, `test_a_lying_git_is_refused` |
| A02 | Independent executable | PASS | BLOCKED | Tests `test_only_standard_library_imports`, `test_runtime_uses_no_network_and_only_runs_git`, `test_usage_errors_exit_2`; suite run on Python 3.10, 3.11, 3.12 and 3.13 |
| A03 | Strict gate validation | PASS | BLOCKED | N04, N08–N11, N16, N17 |
| A04 | Strict reference validation | PASS | BLOCKED | N01–N03, N12–N15; test `test_all_released_rows` compares the sort with upstream |
| A05 | Pair validation | PASS | BLOCKED | N05–N07, P04, P07; 233 pairs, 0 with differing logits, 0 flips, each reported separately |
| A06 | Decision and scoring semantics | PASS | BLOCKED | P01–P07; test `test_random_rosters_with_many_ties` compares 5,000 random cases with upstream |
| A07 | Baseline expected result | PASS | BLOCKED | `results/release_report.json`: every registered value matches |
| A08 | Positive and negative controls | PASS | BLOCKED | `results/controls.json`: 26 of 26 registered controls (97 subcases) and extra X01; `results/sensitivity.json`: 40 of 40 planted defects detected |
| A09 | Reviewer-facing evidence | PASS for developer scope | BLOCKED | `evidence/`: replay from a fresh clone, logs, hashes, manifest, sealed archive |
| A10 | Inference boundary | PASS for inspection | BLOCKED | `results/source_inspection.json`; FINDINGS F04, F05 |
| – | Model inference | UNSUPPORTED | UNSUPPORTED | Reserved for 001B; excluded from the PASS count |

## Controls

Every negative control must produce its registered refusal **and** the exact expected set of reason codes.

| ID | Subcases | Reason code or outcome | ID | Subcases | Reason code or outcome |
|---|---:|---|---|---:|---|
| N01 | 2 | `REF_MISSING` | N14 | 3 | `REF_SCORE_SHAPE` |
| N02 | 2 | `REF_KEY_DUPLICATE` | N15 | 10 | `REF_SCORE_VALUE`, `NUMBER_NOT_FINITE` |
| N03 | 1 | `REF_EXTRA` | N16 | 10 | `JSON_*`, `FILE_EMPTY` |
| N04 | 1 | `GATE_KEY_DUPLICATE` | N17 | 19 | `GATE_*` schema codes |
| N05 | 2 | `PAIR_INCOMPLETE` | N18 | 4 | `INPUT_NOT_PINNED`, structure still VALID |
| N06 | 5 | `PAIR_FIELD`, `PAIR_ANSWER` | P01 | 1 | Selected |
| N07 | 4 | `PAIR_CANDIDATE`, `PAIR_NOT_REVERSED` | P02 | 3 | Abstained |
| N08 | 1 | `GATE_ID_DUPLICATE` | P03 | 2 | First canonical maximum |
| N09 | 2 | `GATE_ANSWER` | P04 | 2 | Same ID, 0 flips |
| N10 | 4 | `GATE_ANSWER` | P05 | 2 | Wrong selection reported |
| N11 | 2 | `GATE_ID_RESERVED` | P06 | 2 | Missed selection reported |
| N12 | 5 | `REF_ORDER` | P07 | 4 | One flip, baseline comparison fails |
| N13 | 2 | `REF_ORDER_NOT_CANONICAL` | P08 | 2 | Identical output |

## Hypotheses

| ID | Outcome |
|---|---|
| H01 | Supported (F04) |
| H02 | Supported at the baseline; later upstream commits pin the revisions (F05) |
| H03 | Supported, for a stronger reason than registered: each pair is one identical model input (F03) |
| H04 | Supported: all 466 rows and 233 pairs satisfy the stronger checks (F01) |

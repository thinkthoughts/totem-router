# RLT-TOT-001A-P developer report

Registration: [`../001A/UPSTREAM-PORT.md`](../001A/UPSTREAM-PORT.md) at `7a9bf77330b74ecbfc9298af497543b9ce2f28bb`.
Port candidate: `ac5f9af6135a7ac6041c0271fe8dda1db57b90c4` on `rlt-tot-001a-pr`, one commit on base
`f4e9340056248211720ab7f95a0ce16f42d3ab8a`. **Status: developer candidate; acceptance pending independent replay.** The accepted
001A decision, code and evidence are unchanged.

## Requirements

| ID | Developer | Independent | Evidence |
|---|---|---|---|
| P01 | PASS | BLOCKED | `results/port.diff`: 3 files, 578 lines added, 0 removed. The parent is the base, and both data blobs and SHA-256 match |
| P02 | PASS | BLOCKED | Replay runs the script from an exported tree with no `.git`, with network, subprocesses and non-standard imports blocked. Suite passes on Python 3.10–3.13 |
| P03 | PASS | BLOCKED | `results/release_report.json`; N18, C10, C11. Fixture reports always say `releasedBytes: not checked` |
| P04 | PASS | BLOCKED | N01–N17. Refused evidence prints reasons and `results: null` |
| P05 | PASS | BLOCKED | E01–E03; tests `NullContext` and `MatchesTheRouter` (all released rows and 1,000 random rosters) |
| P06 | PASS | BLOCKED | `results/release_report.json`: 466 rows, 233 pairs, 233 distinct inputs, 464/0/2/0, 0 pairs with different scores; E04 agrees with the reviewer's scorer |
| P07 | PASS | BLOCKED | `results/port_controls.json`: 26/26 controls, 11/11 challenges, 4/4 port checks. `results/port_sensitivity.json`: 50/50 |
| P08 | PASS for the developer replay | BLOCKED | `evidence/` |
| P09 | PASS | BLOCKED | README section in the diff; [PR.md](PR.md) |

BLOCKED means awaiting the independent replay. Any mandatory FAIL or BLOCKED holds the upstream submission.

## Control mapping (P07)

`port_controls.py` imports the accepted 001A mutations and the reviewer's fixtures unchanged. All 26 controls and all 11
challenge categories run. The 97 registered subcases become 93: P05, P06 and P07 each ran every altered file twice in 001A, with
and without `--expect-baseline`, and the port has one mode for them. The PR's own tests cover the same rules on separate
fixtures, as shown below.

| 001A | Port result | PR test |
|---|---|---|
| N01–N05 | Same refusals; N02 code renamed `REFERENCE_KEY_DUPLICATE` | `test_coverage` |
| N06, N07 | Same | `test_pairs` |
| N08–N11 | Same | `test_gate_fields` |
| N12–N14 | Same | `test_reference_fields` |
| N15 | Same; a 401-digit integer is now refused as `REF_SCORE_VALUE` | `test_json`, `test_reference_fields` |
| N16 | Same | `test_json` |
| N17 | Same, except null `sharedContext` (below) | `test_gate_fields`, `NullContext` |
| N18 | Same refusal; counts are now withheld | `test_changed_release_files_are_refused_even_when_valid` |
| P01–P04 | Same | `test_single_candidate`, `test_scoring`, `MatchesTheRouter` |
| P05–P07 | Same counts; mismatch reported as `matchesExpectedCounts: false`, exit 0 | `test_scoring` |
| P08 | Same | `test_command_line` |
| C01–C11 | Same outcomes; C11 is presented in a copied `eval/` folder | Spread across the classes above |
| X01 | Covered by C10 and N18 | `test_changed_release_files_are_refused_even_when_valid` |

## Intentional differences from 001A, for reviewer approval

1. **Null `sharedContext` is accepted** and sorts as omitted, following upstream PR #2. Pair metadata is compared raw: null in
   one direction and omission in the other is refused (E03). The 001A mutation for null sets it on a different agent in each
   direction, so it is still refused, now as a pair mismatch.
2. **Release mode takes no paths.** It reads the files beside the script. Altered release input is tested in a copied folder.
3. **Git provenance is removed**, as registered. `releasedBytes: match` means equal SHA-256 and carries no claim of Git lineage.
4. **Counts are withheld on an integrity failure.** 001A printed them beside the refusal.
5. **Expected counts are stricter.** They include distinct inputs and pairs with differing scores. One altered score in one
   direction therefore shows as a mismatch even when every decision is unchanged.
6. **Left out as beyond the registered port:** category and kind breakdowns, tied-row list, decisions file, semantic digest,
   and the list of unrecognized members. Unknown members are still accepted and compared between directions (C09).
7. **Printed problems stop at 20.** `problemCounts` covers all of them.

## Findings

- **PF01. Upstream changed one rule the port depends on.** Between the 001A baseline and the port base, `canonical` began
  treating null as omitted. The released files contain no null, so their order and results are the same under both rules.
- **PF02. The PR's tests had one weak spot, now fixed.** The first sensitivity run planted a defect that ignored the task when
  counting distinct inputs, and the tests passed. The random-roster test now varies task and kind.
- **PF03. Two developer expectations were wrong and were corrected.** One assumed a one-sided score change would match the
  expected counts (difference 5). The other assumed the 001A null mutation would be accepted (difference 1). The verifier
  was behaving as documented both times.
- **PF04. Line endings matter.** A checkout that converts the data files to CRLF fails the byte check. The message names this
  cause. A `.gitattributes` rule would prevent it and was left out as beyond the registered diff.
- **PF05. Common-key matching remains** in `eval/run_eval.py` at the base. It motivates the contribution; the released files
  are complete.

## Limits

Expected totals were known beforehand, so this is reproduction. The developer wrote the port, its tests and the defects; the
50 defects are a chosen sample. The router was compared through its source with `torch` stubbed and a mock tokenizer, so real
tokenizer output and inference stay unassessed. The existing upstream `tests/` folder needs PyTorch and was left unrun.

# RLT-TOT-001A — independent acceptance (Part D)

Decision date: 2026-12-24 (reviewer's local date).

**ACCEPTED — A01–A10, frozen benchmark/reference evidence verification only.**
Model inference remains UNSUPPORTED in 001A. Neither model weight integrity nor inference, ground-truth label validity, training-set independence, latency, generalization, permission enforcement, or production safety has been established. The archive establishes byte integrity and consistency of the presented replay; hashes do not attest to who ran it. The VPS run was performed by Dan and reviewed by a separate AI assistant from the Claude developer. This is not third-party external certification.

## Identity and evidence

| Artifact | Pin |
|---|---|
| Frozen baseline | `7bff03da29a65b46c5eefbcccb72b55fff4710d1` |
| Registration | `7c1f7c3e2b91242121771b103f510aa9d637d6f7` |
| Developer candidate | `519e4809e201c618f91e92370d8cb29e3ecfbeb4` |
| Developer seal | `b2fdabbefb6c286ddf108b691c8c2c553af9e74d` |
| Independent reviewer script | `2c2d266040ff28ae08bd782735a8034521031ef0` |
| Reviewer script Git blob | `422eb19d5899daf9b494e6aef8bf4a51a5b4d094` |
| Developer archive SHA-256 | `4ed4936b8cd6ac041992bd14fbaf80aa87742048f6a4d5e2c2cd1a4353a7f28e` |
| Independent replay archive SHA-256 | `c99040f9e053aea4089295c2379c16700d4a991bbbaf3ab8ea90231843586909` |
| Combined `rlt-tot-001a-vps-evidence.tar.gz` SHA-256 | `5b790800e724a745b7ff18ccb9d66c05e2afb13a42c666e2e188ee41c48f4444` |

The combined archive was received and independently opened without extracting untrusted paths. Its digest matches the reported VPS digest. All 35 files in the replay manifest and all 70 files in the reviewer manifest match, with exact manifest coverage. The reviewer script blob matches the GitHub commit. The developer archive and manifest were checked on the VPS before replay; the combined upload does not include another copy of that developer archive and does not independently re-attest its execution history.

Independent environment: Linux x86_64 6.8.0-138-generic; CPython 3.10.12; Git 2.34.1. Part A: 14/14 sequential steps and 7/7 comparisons PASS, registration and upstream sources unchanged, clean checkout. All five deterministic result files in the independent archive have independently computed Git blob IDs matching the candidate's GitHub contents API:

| Result | Git blob |
|---|---|
| release_report.json | 38c02ad9ba85a804a7c3aee76dd37f23e7d9390f |
| decisions.jsonl | db2c94104a0e8c14042f058bf2ff614df03435c2 |
| controls.json | c3b8830dde107b270ee8c237ce1e8f63f610ebac |
| sensitivity.json | e14107def4651616dc61e189ab51858e350c5a2b |
| source_inspection.json | e89bad16e21a255f0bc4974c9909ed6c84263c4c |

## Results and acceptance requirements

Part B used a separate Python standard-library calculation with stable descending score sorting, not the candidate verifier. 466 gate rows, 466 reference rows, 233 complete forward/reverse pairs, 233 distinct encoded payloads, 464 correct (99.57%), zero wrong agent selections, two misses (U029/fwd and U029/rev), zero chosen-agent flips and zero paired logit-vector differences. The effective request-level result is 232/233, not 466 independent tasks. Both directions of every pair have the same defined encoded payload. This does not entail a claim about the actual tokenizer output or executed model.

Part C: 11/11 reviewer-authored, precommitted black-box challenges PASS; the challenge plan's input hashes, observed reports, exit codes and expected positive metrics were checked against the uploaded files. C10 accepts structurally valid changed evidence only as a fixture, not as authentic release evidence; C11 rejects a mutation isolated to two reference rows at the frozen-input integrity gate despite valid structure.

| ID | Decision | Reviewed evidence |
|---|---|---|
| A01 | PASS | Pinned commit, original blob inventory, input SHA-256, fresh replay and identical deterministic results. |
| A02 | PASS | Standard-library CLI, no model dependency; candidate's test stage and ordinary-user VPS execution. |
| A03 | PASS | Registered gate controls; independent escaped-duplicate and metadata mismatch refusals. |
| A04 | PASS | Registered reference controls; independent row-order, Unicode canonical-order and pin challenges. |
| A05 | PASS | Complete 233 pairs; independent payload reconstruction, mismatch challenge and deliberately altered flip. |
| A06 | PASS | Separate stable-score calculation; ties, extreme finite logits, smallest positive margin and signed-zero controls. |
| A07 | PASS | Registered metrics and missed keys exactly reproduced. |
| A08 | PASS | 26/26 registered controls, 97 registered subcases, extra X01; 40/40 planted defects detected; 11/11 reviewer controls. |
| A09 | PASS | Two-machine developer/independent replay, exact pins and manifest coverage, preserved logs and combined archive verified. |
| A10 | PASS (inspection only) | Baseline loader and common-key evaluator findings reproduced; later upstream changes checked separately. |
| Model inference | UNSUPPORTED | Actual logits from pinned weights not established; 001B only. |

## Review of implementation interpretations

Accepted for this frozen release: Git SHA-1 object IDs plus SHA-256 raw byte pins (latter recorded after registration, before acceptance); unknown fields accepted and pair-compared, not evidence of semantic validity; optional set/cat strings, ms/tokens only informational; acceptable IDs as sets with no duplicates; exact case-sensitive reserved sentinels; allowed empty non-ID strings consistent with baseline; finite binary64 scores, first canonical maximum and abstention at equality; LF framing, no mandatory terminal LF, blank-line refusal and depth-32 implementation guard; refusal for unreadable rows even where exhaustive coverage diagnoses cannot be produced.

These are baseline evidence-schema conventions, not universal API specifications. In particular the newer upstream API accepts null sharedContext as omitted. Do not mechanically generalize the baseline verifier's stricter optional-string schema to arbitrary future releases. The binary64 choice does not establish exact-real semantics beyond the represented scores. Unknown-field handling does not certify those fields' truth or authenticity.

## Findings disposition

- F01: confirmed by both replays and separate scorer; U029 values independently read (abstain 21.5; best candidate 14.9375; acceptable c2 13.1875).
- F02: confirmed independently by C10/C11. Structural validity and correct arithmetic do not attest score authorship.
- F03: confirmed at payload level (233 distinct payloads and 233 identical paired score vectors); canonical sorting makes each directional pair equivalent under the defined encoding. Comparison-model sorting conditions are not established; do not assert model-specific order robustness or directly infer comparative superiority.
- F04: confirmed from baseline inspection, replayed source-inspection output, and direct source read at the later upstream commit. Common-key matching remains; published input files themselves are complete.
- F05: baseline finding supported by replayed inspection; newer upstream resolves and passes pinned default base/adapter revisions. No weights downloaded; published weight SHA-256 not independently verified. Credit upstream PR #3, not RLT, for the revision-pinning fix.
- F06: direct source inspection confirms fetch/parse failure fallback to zero margin at baseline and in the later loader. No nonzero-margin failure observed in the released benchmark.
- F07: repository identity clarification below; maintainer confirmation of repo relationship still open.
- F08: confirmed independently from archived gate fixtures, 35 verbatim labels and 22 after underscore-to-hyphen normalization. Do not silently merge in released reports.
- F09: reference file median ms = 25.216621500021574, no hardware field. This cannot establish or contradict a claimed latency on specified hardware. Comparative-model rows, earlier sets, scenario count and cost are outside evidence accepted here.
- F10: independent scorer confirms four tied-top-candidate rows U046/fwd, U046/rev, U105/fwd, U105/rev; independently checked synthetic tie breaking, not assumed from those abstentions.
- F11: developer recorded an initially weak N12 subcase. The corrected 97-subcase suite and 40-defect sensitivity result reproduced, but the chronology of the earlier development run was developer-reported, not independently observed. No new deficiency in registered 001A requirements emerged.

## Dated upstream clarification (additive; registration unchanged)

The registration correctly freezes an available snapshot at `linbrandon4/totem-router`; GitHub returned that snapshot and the initial fork at the same baseline. The README installation URL identifies `brandontautuan/totem-router`, whose public main was independently checked at `f4e9340056248211720ab7f95a0ce16f42d3ab8a` (2026-12-14). Its gate and reference Git blobs match the frozen baseline exactly. That newer repository contains merged [PR #3](https://github.com/brandontautuan/totem-router/pull/3), which pins the default Hub revisions. The reference evaluator still calculates its match denominator over common keys. The evidence is consistent with the README-linked repository being the maintained upstream; confirm with the author before PR submission. Do not alter or rewrite the original registration, fork candidate, or developer evidence.

## Publication / proposed upstream contribution

001A is accepted only for the registered frozen release. Prepare a distinct, minimal upstream-facing patch on the maintained upstream's current revision: standalone, model-independent verification of released benchmark evidence with exact coverage, duplicate/pair checks, fixed-margin decision arithmetic, pin checks and targeted controls. Keep the complete RLT registration/replay evidence in the fork; link it from the PR rather than exporting the entire research tree if unnecessary. Revalidate current schema and source differences before submission, and do not re-propose already merged revision pinning. No upstream PR has been opened.

001B remains a separate registration for pinned-weight inference and adversarial evaluation, subject to obtaining a suitable GPU or collaborating with the author.

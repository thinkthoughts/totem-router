# RLT-TOT-001A findings

Baseline `7bff03da29a65b46c5eefbcccb72b55fff4710d1`, inspected 2026-12-24. Developer findings, awaiting independent review.
No registered requirement was contradicted.

## Results

**F01. The registered result is reproduced.** From the frozen bytes: 466 gate rows, 466 reference rows, 233 complete pairs,
464 correct, 0 wrong, 2 missed, 0 flips. Both misses are request U029, where the stored abstention logit (21.5) exceeds the
best candidate's (14.9375). The acceptable agent, c2, scored 13.1875.

**F02. Structure and arithmetic leave authorship of the scores open.** Control X01 changes one logit from 25.375 to 25.5.
The altered file passes every structural check and gives the registered counts; only the byte pin refuses it. The release
offers score agreement with its answer key, and 001B would be needed to tie the logits to the published weights.

**F03. The two directions of each pair are the same model input.** The encoder sorts candidates before building the prompt.
For all 233 pairs, forward and reverse rows then hold identical content, and their stored logits are identical too. So:

- The benchmark holds 233 distinct model inputs, each counted twice. 464/466 equals 232/233 requests, the same 99.57%.
- Zero flips follows from the sorting, given deterministic inference. It confirms the canonical sort works, and leaves the
  model's own sensitivity to candidate position unmeasured.
- The README's comparison models show 3, 4 and 17 changed answers. The release leaves open whether they received sorted
  rosters, so that column may compare different conditions.

## Evaluator and loader at the baseline

**F04. The evaluator accepts incomplete reference evidence (H01).** `eval/run_eval.py` lines 41–48 compare only keys present
in both files. Running those statements on small inputs gives:

| Reference or gate condition | Upstream report |
|---|---|
| One of two reference rows missing | `matchesReference` 1/1 |
| Reference file empty | 0/0 |
| Unknown extra row | 2/2 |
| Repeated key with contradicting scores | 2/2, last row wins |
| Reverse mate missing from the gate | 0 flips (line 37 falls back to the forward decision) |

The denominator does reveal a shortfall to an attentive reader. The script exits 0 whatever the match count, and it compares
decisions only, so differing logits go unreported. The released files are complete, so the published numbers are unaffected.

**F05. The published model identifiers are documentation at the baseline (H02).** None of the 13 download or load calls
passes a revision (`totem_router/router.py` lines 59, 85, 87, 88; `serve/serve_router.py` lines 92, 99, 101, 104;
`serve/merge_adapter.py` lines 27, 28; `train/train.py` lines 16, 17, 21). The base revision and adapter SHA-256 appear in no
Python file, and `adapter_config.json` has `revision: null`. `merge_adapter.py` records the adapter's SHA-256 in its output
manifest without comparing it to the published value. This concerns reproducibility; it is no sign that weights changed.

*Upstream has since addressed most of this.* `brandontautuan/totem-router` main at `f4e9340056248211720ab7f95a0ce16f42d3ab8a`
(2026-12-14) pins the default base and adapter revisions. At that commit, by text search, the adapter SHA-256 is still
absent from the code. Any message to the authors should credit the fix.

**F06. A failed margin lookup is silent.** `_abstain_margin` (`router.py` lines 53–67) returns 0.0 if `routing.json` cannot be
fetched or parsed. The released margin is 0.0, so today's behaviour is the same; a future nonzero margin could be lost unnoticed.

## Release description

**F07. The upstream repository needs confirming.** The registration names `linbrandon4/totem-router`, whose main is at the
baseline. The README, the model card and the commit authorship point to `brandontautuan/totem-router`, whose main is 7 commits
ahead and carries tag `v1.0.0` at the baseline. The registration is preserved as written; a dated amendment could record this.
The two evaluation data files are unchanged in those 7 commits.

**F08. Category labels are spelled two ways.** The 35 labels become 22 once underscores and hyphens are unified
(`evidence_scope`, `evidence-scope`). Both spellings occur in both sets. Reports keep the labels verbatim; anyone totalling by
category should merge them deliberately.

**F09. Several README claims rest on evidence outside the release.** These include the Claude comparison rows, the five
earlier test sets (1,142 decisions), the 20 company scenarios, and the latency and cost tables. The stored `ms` values have a
median of 25.2 ms and no hardware label, so they neither support nor contradict the README's 90 ms figure.

**F10. Tie-breaking is unused in the published result.** Four rows (U046 and U105, both directions) tie for the top
candidate, and all four correctly abstain.

## Development record

**F11. The sensitivity check exposed a gap in the developer's own controls.** The first N12 "repeated ID" case also omitted an
ID, so a verifier comparing orders as sets still passed. A subcase that repeats an ID and omits none was added. The verifier
already refused that input; the control had been too weak to show it.

## Limits

- The hypotheses and expected counts were known before implementation (registration, section 1), so this is a reproduction.
- The verifier, controls, defects and documents share one developer. The reviewer's own challenges are the independent test.
- The 40 planted defects are a chosen sample; detecting them all says nothing certain about defects outside it.
- Baseline source was inspected by reading and parsing. No weights were downloaded and no inference was run.

# RLT-TOT-001A-P — upstream contribution preparation

Registered 2026-12-24 after 001A acceptance. Status: REGISTERED; port not implemented or accepted. This is a new engineering candidate, not an amendment to the accepted 001A requirements.

## Pins and scope

- Accepted verifier candidate: `519e4809e201c618f91e92370d8cb29e3ecfbeb4`.
- Independent acceptance record: `3e98e87d38bd8ff86294ab3c126954ba68b43c4c`, in the RLT review branch.
- Maintained repository identified by release README: https://github.com/brandontautuan/totem-router (confirm PR destination with maintainer if repository provenance remains ambiguous).
- Port base: `f4e9340056248211720ab7f95a0ce16f42d3ab8a` (upstream main observed 2026-12-24).
- Developer branch: `thinkthoughts/totem-router:rlt-tot-001a-pr`, created directly from the port base. The accepted 001A branch and review evidence remain unchanged.
- Upstream PR #3 already pins default base and adapter revisions. Do not duplicate, alter or claim credit for that change.
- No model weights, GPU, proprietary service access, training or inference required. No upstream issue or PR submission until independent port review.

The base has the same exact gate/reference blobs as 001A: `02224e6718a05d81b49d32e36a1ea8c66cac95f3`, `612067156c49a97e159f42afcf3c1c7d801865b2`. Its README, encoding.py, router.py and run_eval.py differ from the original registered release. Inspect those differences; no claims about newer runtime implementation are implied by 001A.

## Intended upstream diff

Prefer only:
- `eval/verify_reference.py`: standalone standard-library CLI, adapted from accepted 001A code.
- `eval/test_verify_reference.py`: targeted tests with independent fixtures, runnable without model dependencies.
- A short README reproduction subsection, credit and limitation statement.

Optional additional small helper or test fixture only if justified. No sealed archive, large research tree, upstream benchmark data changes, router/training/serving changes, changes to existing model comparison numbers, or unrelated refactors in the upstream patch. Preserve Apache-2.0 attribution and link the independent acceptance separately.

## Port acceptance gates

| ID | Requirement |
|---|---|
| P01 | Port branch is directly based on the pinned upstream revision; report exact diff and prove release input bytes unchanged. |
| P02 | Python 3.10+ standard library CLI works from fresh checkout with no Torch, Transformers, PEFT, model, GPU, Git history dependency or network. Default release inputs resolve relative to the script; an explicit fixture mode may use alternate paths. |
| P03 | For the published release, require exact frozen SHA-256 input bytes (gate fc716f54e45caa15593d39ae113959b86294f55ae25c22c7eb71ac1944f38725; reference 1a3ce42bacb0a115db8913bd32afcdfc380fee52957c7a4afc1e187d5f3ec82a), then structural validation and registered score reproduction. A pinned-input match is not Git lineage or inference authenticity. Fixture mode must never claim release authenticity. |
| P04 | Strict JSONL, finite numeric scores, complete unique key coverage, unique roster IDs, valid nonempty answer sets, exact canonical reference order, vector lengths, complete reversed pairs with matching metadata. Reject duplicate JSON members, duplicate/missing/extra rows, incomplete pairs, malformed or ambiguous answers and reserved scoring-sentinel IDs. Nonzero exit on invalid proof material, attributable diagnostic, no misleading success counts. |
| P05 | Match current upstream canonical sort, abstention and tie semantics without importing ML-dependent modules. Explicitly test the newer sharedContext null-as-omitted convention and document whether raw fixture pair metadata is required identical or normalized; do not silently conflate the stricter 001A frozen schema with the current API. Explain reserved ID restrictions as evidence-format rules, not new runtime permissions. |
| P06 | Report 466 rows, 233 pairs, 464 correct, 0 wrong, 2 missed U029/fwd and U029/rev, 0 flips at release margin 0; paired logits equal. Distinguish 233 distinct encoded payloads from 466 rows, with no unsupported model claims. |
| P07 | Preserve behavior for all 26 registered 001A controls and 11 reviewer challenge categories via an explicit coverage or mapping matrix maintained in RLT review evidence, adapting only intentional interface/output changes. Every omitted control needs rationale and equivalent test or explicit reviewer approval; do not claim original sensitivity coverage transfers to changed code. Add positive and negative null-context checks. In particular a valid altered fixture is evaluable but the same changed release input must be refused; reordered reference rows valid as fixture but must fail frozen-byte integrity if presented as release. |
| P08 | Fresh-clone developer replay and independent second-machine replay on the port candidate. Record candidate commit, input hashes, all commands, tests, outputs, diff and verdict; retain evidence on the RLT research/review branch or separately sealed artifact, outside PR diff. Any failed mandatory gate prevents upstream submission. |
| P09 | README documents one model-free command, one test command, explicit criteria and interpretation limits. Clearly distinguishes stored-score agreement from executing the model; credits the upstream revision-pinning fix where relevant. Provide concise PR title and body; no upstream submission from development task. |

Expected benchmark totals are known before development. They are reproduction criteria rather than an unknown prediction. The existing evaluator's common-key matching remains a useful reason for the contribution; the provided official reference files themselves are complete and their published numbers are unaffected. Avoid framing this as a production authorization/security flaw.

The proposed port intentionally simplifies Git-object provenance checks for an ordinary source archive or shallow checkout. The full 001A provenance implementation and evidence remain available in the separate accepted research branch. Do not change the original acceptance decision or claim the port accepted before replay.

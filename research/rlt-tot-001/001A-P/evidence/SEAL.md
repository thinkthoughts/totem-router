# RLT-TOT-001A-P developer evidence seal

| Item | Value |
|---|---|
| Port candidate | `ac5f9af6135a7ac6041c0271fe8dda1db57b90c4` (`rlt-tot-001a-pr`) |
| Port base | `f4e9340056248211720ab7f95a0ce16f42d3ab8a` |
| Tools commit | `3402dd206e0cf4acb7e17d37b62d28b9ecbcede2` (`rlt-tot-001a-review`) |
| Registration commit | `7a9bf77330b74ecbfc9298af497543b9ce2f28bb` |
| `eval/gate.jsonl` SHA-256 | `fc716f54e45caa15593d39ae113959b86294f55ae25c22c7eb71ac1944f38725` |
| `eval/reference_scores.jsonl` SHA-256 | `1a3ce42bacb0a115db8913bd32afcdfc380fee52957c7a4afc1e187d5f3ec82a` |
| Evidence archive SHA-256 | `9a2cb599066f1642516991be0f98b05a25e1d9d10bd342888759e4c00ffc0853` |
| Replay | Fresh clones from GitHub, Python 3.10.20, developer role, 2026-12-24: PASS |
| Independent acceptance | Pending |

```sh
cd research/rlt-tot-001/001A-P/evidence
sha256sum -c RLT-TOT-001A-P-developer-evidence.tar.gz.sha256
D=$(mktemp -d) && tar -xzf RLT-TOT-001A-P-developer-evidence.tar.gz -C "$D"
cd "$D/evidence" && sha256sum -c MANIFEST.sha256
```

Timestamps make each archive hash unique, so compare the results inside between machines. These hashes detect later changes;
they carry no proof of who ran the replay.

# RLT-TOT-001A developer evidence seal

| Item | Value |
|---|---|
| Candidate commit | `519e4809e201c618f91e92370d8cb29e3ecfbeb4` |
| Registration commit | `7c1f7c3e2b91242121771b103f510aa9d637d6f7` |
| Baseline commit | `7bff03da29a65b46c5eefbcccb72b55fff4710d1` |
| `eval/gate.jsonl` SHA-256 | `fc716f54e45caa15593d39ae113959b86294f55ae25c22c7eb71ac1944f38725` |
| `eval/reference_scores.jsonl` SHA-256 | `1a3ce42bacb0a115db8913bd32afcdfc380fee52957c7a4afc1e187d5f3ec82a` |
| Evidence archive SHA-256 | `4ed4936b8cd6ac041992bd14fbaf80aa87742048f6a4d5e2c2cd1a4353a7f28e` |
| Replay | Fresh clone from GitHub, Python 3.10.20, developer role, 2026-12-24: PASS |
| Independent acceptance | Pending |

The archive holds every command, status, stdout and stderr, the environment, the results, and a SHA-256 manifest:

```sh
cd research/rlt-tot-001/001A/evidence
sha256sum -c RLT-TOT-001A-developer-evidence.tar.gz.sha256
mkdir /tmp/tot && tar -xzf RLT-TOT-001A-developer-evidence.tar.gz -C /tmp/tot
cd /tmp/tot/evidence && sha256sum -c MANIFEST.sha256
```

Timestamps and logs make each replay's archive hash unique. Compare the results inside, not archive hashes, between machines.
These hashes detect later changes; they carry no proof of who ran the replay.

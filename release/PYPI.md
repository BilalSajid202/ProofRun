# ProofRun

ProofRun is an offline CLI that checks whether a project's required tests and build steps passed against the files currently under review. It compares local Git snapshots, policy, runtime, test scope and evidence age. A source edit or a newer interrupted attempt blocks reuse of an earlier pass.

## Install

Use a fresh virtual environment with CPython 3.11–3.14 and Git installed.

```sh
python -m pip install proofrun-verifier
proofrun --help
```

The distribution is **proofrun-verifier**. The command is **proofrun**. The separate PyPI project named proofrun is unrelated. Keep them in separate environments.

## Start a review

Set up a [trusted profile and policy](https://github.com/BilalSajid202/ProofRun/blob/main/release/OPERATIONS.md) outside the repository. Start in the candidate Git root.

```sh
proofrun verify --profile release
proofrun run --profile release
proofrun verify --profile release --format json --summary-only
```

Verification reads existing evidence. Run starts the approved checks in a preloaded, network-disabled Linux container on a local Docker engine. The operator supplies the image, commands and expected pytest node IDs. ProofRun does not fetch dependencies or certify the quality of test assertions.

For example profiles, the offline installers, checksums, optional Claude Code and Codex adapters and known platform limitations, see [GitHub Releases](https://github.com/BilalSajid202/ProofRun/releases).

# Releasing ProofRun

The package on PyPI is **proofrun-verifier**. Keep the import and console command named **proofrun**. The unrelated project called proofrun must never be used for this installation.

1. In a clean trusted checkout update the version, the wheel metadata if needed, installer test expectation and release links. Keep only the matching wheel in wheelhouse. Run `python -I tools/build.py` and `python -B tools/bundle.py`. The first builds the offline wheel and inventory. The second checks the inventory and produces the installers and SHA256SUMS under dist.
2. Review the changed files and hashes. Test the installed package using its interpreter with `-I -B tools/test_installed.py`, then run `python -I tools/test_bundle.py`. Record any coverage gaps. Set PROOFRUN_TEST_IMAGE only to an approved locally staged image for the Docker tests.
3. Set TAG, WHEEL and SHA256 in .github/workflows/publish.yml to the new version and reviewed digest. Commit and push to main. Dispatch Check release installers. Check each supported runner before release.
4. Create a GitHub release at that same main commit. Attach the two archives, single-file installer, wheel and SHA256SUMS. Compare the downloaded assets to their local digests. Do not replace published wheels.
5. Configure PyPI Trusted Publishing for BilalSajid202/ProofRun, publish.yml and the pypi environment on GitHub. Restrict that environment to main. Manually dispatch Publish released wheel to PyPI on main before advancing the branch. The job checks that the published tag resolves to the workflow commit and verifies the downloaded wheel before requesting an OIDC-backed upload. No source checkout, rebuild or stored PyPI token is needed.
6. Compare the PyPI file hash with the offline lock and test installation in an empty environment. If a published version needs correction, release a new version.

The hosted workflows are maintainer operations for testing and distributing releases. End users can operate ProofRun entirely offline.

## GitHub release 1.0.0

[Release v1.0.0](https://github.com/BilalSajid202/ProofRun/releases/tag/v1.0.0) points to [aeaa9c9](https://github.com/BilalSajid202/ProofRun/commit/aeaa9c95f62151bc719960acf4d8ad5596d94957). All five public downloads matched the local files. The [installer workflow](https://github.com/BilalSajid202/ProofRun/actions/runs/51836645256) records platform results. The macOS jobs were queued at publication.

| File | Verified SHA-256 |
| --- | --- |
| Windows ZIP | `49fd8acd0e1027a3dfa3f7655c3b95dc6487602e7bdfd1b08fd0698e7a2b889f` |
| Linux and macOS archive | `7bef5d7efe6b7ca1ec2c20760881ec7521f0afc9f3d99ac26556bb7d7028ad25` |
| Single-file installer | `416c99b9991cc5b5e2a52e05ebe16ddd13715d496f3cd9c643286f92cf2990bd` |
| Python wheel | `7fa3c55c8e48b8a435e00f72d047a0e39456f67a40f4caba236966bee73795aa` |
| SHA256SUMS | `754abac5457cda48e69f74636e239be5f0ed967459e9e073a551b6096f385798` |

## PyPI release 1.0.0

The [Trusted Publishing run](https://github.com/BilalSajid202/ProofRun/actions/runs/51836866608) published [proofrun-verifier 1.0.0](https://pypi.org/project/proofrun-verifier/1.0.0/). The PyPI file digest matched the GitHub wheel and the offline lock. A fresh Windows CPython 3.12 environment installed the distribution directly from the public index with the cache disabled and hash verification enabled. The installed CLI reported three missing checks, passed the unit, integration and build checks, verified the pass, and returned three stale results after an edit.

For online installation in a dedicated environment, run:

```sh
python -m pip install proofrun-verifier==1.0.0
proofrun --version
```

For offline use follow the [installation guide](README.md).

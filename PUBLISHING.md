# Releasing ProofRun

The package on PyPI is **proofrun-verifier**. Keep the import and console command named **proofrun**. The unrelated project called proofrun must never be used for this installation.

1. In a clean trusted checkout update the version, the wheel metadata if needed, installer test expectation and release links. Keep only the matching wheel in wheelhouse. Run `python -I tools/build.py` and `python -B tools/bundle.py`. The first builds the offline wheel and inventory. The second checks the inventory and produces the installers and SHA256SUMS under dist.
2. Review the changed files and hashes. Test the installed package using its interpreter with `-I -B tools/test_installed.py`, then run `python -I tools/test_bundle.py`. Record any coverage gaps. Set PROOFRUN_TEST_IMAGE only to an approved locally staged image for the Docker tests.
3. Set TAG, WHEEL and SHA256 in .github/workflows/publish.yml to the new version and reviewed digest. Commit and push to main. Dispatch Check release installers. Check each supported runner before release.
4. Create a GitHub release at that same main commit. Attach the two archives, single-file installer, wheel and SHA256SUMS. Compare the downloaded assets to their local digests. Do not replace published wheels.
5. Configure PyPI Trusted Publishing for BilalSajid202/ProofRun, publish.yml and the pypi environment on GitHub. Restrict that environment to main. Manually dispatch Publish released wheel to PyPI on main before advancing the branch. The job checks that the published tag resolves to the workflow commit and verifies the downloaded wheel before requesting an OIDC-backed upload. No source checkout, rebuild or stored PyPI token is needed.
6. Compare the PyPI file hash with the offline lock and test installation in an empty environment. If a published version needs correction, release a new version.

The hosted workflows are maintainer operations for testing and distributing releases. End users can operate ProofRun entirely offline.

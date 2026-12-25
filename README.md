# ProofRun

ProofRun checks whether local evidence still applies to the files under review. Only exit 0 means the requested operation passed. See the [specification](ProofRun-SRS.md) and [operator guide](release/OPERATIONS.md).

## Install from a release

Download the [latest release](https://github.com/BilalSajid202/ProofRun/releases/latest) and verify its SHA-256 against the release checksums. Install CPython 3.11–3.14 with venv, pip and Git beforehand. The installers use local files only.

| Platform | Download | Command |
| --- | --- | --- |
| Windows | Extract the Windows ZIP | Run `./Install-ProofRun.cmd` inside the extracted folder |
| Linux or macOS | Extract the Linux-macOS archive | Run `sh install.sh` inside the extracted folder |
| Any supported platform | Single-file Python installer | Run `python -I ProofRun-1.0.0-install.pyz` |

By default the installer creates a private environment and launcher under `~/ProofRun`. Open a new terminal on Windows. On Unix, include `~/.local/bin` in PATH. Use `--prefix PATH` for a fresh installation without PATH changes. Existing unrelated directories and commands are preserved. For a different installed Python, run `python -I install.py` from the unpacked release.

Read `~/ProofRun/OPERATIONS.md` for configuration. The installer places templates in `~/ProofRun/examples` and leaves existing profiles and evidence alone. For upgrades keep the previous directory and install into a fresh prefix. To uninstall, remove the launcher link or PATH entry and the dedicated installation directory after backing up any changes. Configuration and evidence live separately.

## Manual offline installation

The distribution name is **proofrun-verifier**. The CLI and Python package are named **proofrun**. The PyPI project called proofrun belongs to another product. Use a separate environment.

Use a fresh CPython 3.11–3.14 environment with pip and Git available locally. Verify the release against a separately trusted inventory before installing. The media include a pure Python wheel and no third-party runtime dependencies.

```text
python -I tools/check_media.py /trusted/inventory.json
python -m pip --isolated install --no-index --find-links ./wheelhouse --require-hashes -r ./release/requirements.lock
proofrun --version
proofrun --help
```

Stage [the example configuration](examples) outside the candidate, replace the placeholder image ID with the approved local Linux image ID and review the required test IDs. Run these commands from the Git root. Start execution only after reviewing the policy.

```text
proofrun verify --profile release
proofrun run --profile release
proofrun verify --profile release --format json --summary-only
```

Verification reads local files and Git metadata. Execution requires a preloaded image and a trusted local Docker engine running Linux containers. ProofRun never installs runner dependencies. Review [acceptance status](release/ACCEPTANCE.md) before release use.

## Development

Run `python -B -m unittest discover -v` at the source root. Set `PROOFRUN_TEST_IMAGE` to a staged Linux image ID with Python at `/usr/local/bin/python`, pytest 8.4.2, `/usr/bin/env` and the standard Alpine utilities to include live tests. Use `python -I tools/build.py` to regenerate media after changes. Keep the installation environment outside the checkout.

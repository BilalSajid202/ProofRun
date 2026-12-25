# ProofRun 1.0.0 candidate verification

The original test wheel SHA-256 was `b6086deb3b199289ff6b96c27c78b79015dcffe7726efd7930d203a0d3b49030`. The public distribution uses the distinct name proofrun-verifier and the same Python modules. Its wheel SHA-256 is `7fa3c55c8e48b8a435e00f72d047a0e39456f67a40f4caba236966bee73795aa`. A Windows user installation of the renamed wheel reported the three missing checks, ran them successfully and returned PASS on subsequent verification. The development reviewer was Codex on 2026-12-25. Independent release approval remains open. A fixture pass applies only to the environments below. Keep this report with the matching inventory and lock file.

## Environments and reproduction

* Windows 11 Pro x64, Git 2.47.1, CPython 3.12.10 and Docker Desktop Linux x86-64. The live image used Python 3.12 Alpine and pytest 8.4.2. Set PROOFRUN_TEST_IMAGE to a trusted local image ID and run `python -B -m unittest discover -v`. The local Windows account cannot create symlinks. The Linux runs exercise that case.
* Windows portable CPython 3.11.9 and 3.14.0 ran the source suite including the live Docker checks. All three Windows versions passed 33 tests and skipped symlink creation.
* Linux x86-64 CPython 3.11.18, 3.12.16, 3.13.18 and 3.14.11 used separate pre-staged Alpine images based on [test.Dockerfile](../tools/test.Dockerfile). With networking disabled and the checkout mounted read-only, each installed the wheel using the locked command, checked its version and ran the source suite. The four Docker integration tests run separately with the Windows orchestrator. The test images have no access to the Docker socket.
* [Installed CLI smoke test](../tools/smoke.py) used a fresh Windows environment and a copy of the example Git project. Pass the installed executable as the first argument. The expected sequence was three missing, three passing, a passing read-only summary and three stale after editing app.py.
* Each Linux version passed 30 tests with four Docker tests skipped. All 34 cases passed on at least one platform. No raw candidate output is retained.

## Functional acceptance

For the renamed wheel, use `python -I -B tools/test_installed.py` with the installed environment's interpreter. Windows 3.12 passed 33 of 34 tests with only symlink creation skipped. Disconnected Linux 3.11–3.14 passed 30 each, including symlinks, with the four live Docker tests handled by Windows. The installed example and forced recorder exit were also rerun successfully. The earlier and renamed wheels contained byte-identical runtime modules.

| ID | Expected and observed | Result and fixture |
| --- | --- | --- |
| PR-01 | Removing a mandatory ID from the request cannot bypass trusted policy. Invalid and optional-only profiles are refused. | Pass, test_verify.test_pinned |
| PR-02 | Content changes with restored mtime, new files, deletion and mode changes invalidate evidence. A pinned commit survives worktree edits. | Pass, test_verify.test_content and test_revision, test_boundaries.test_modes |
| PR-03 | Printed success with exit 1 failed. Timeout and missing interpreter were incomplete. A killed process recorded 137. | Pass, test_runner.Docker.test_exit and test_faults |
| PR-04 | The expected pytest ID passed. Failures, skipped, substituted and empty collections could not pass. Reused nonces and filters were rejected. | Pass, test_runner.Docker.test_pytest and Recorder.test_account, test_filters |
| PR-05 | A workspace edit while the check slept yielded stale. A simulated mutation of the protected copy invalidated the result. | Pass, test_runner.test_edit_while_running and test_mutation |
| PR-06 | A recorder child exited abruptly during a partial write. Its incomplete journal blocked an older pass without deleting it. Eight simultaneous writers retained distinct attempts. An existing final result resisted overwrite. | Pass, [crash.py](../tools/crash.py) on Linux 3.12, test_store.test_concurrent and test_runner.test_interrupt |
| PR-07 | Newer failure, expiry, dependency changes, a future timestamp and corrupt records all blocked success. | Pass, test_verify.test_latest and test_time_and_corruption |
| PR-08 | Verify left missing state absent, ignored a project startup marker and never ran the check. | Pass, test_verify.test_read_only_summary |
| PR-09 | Preview listed only an expired complete record. Explicit deletion preserved a recent record, an unfinished journal and a linked foreign file. | Pass, test_store.test_purge |

## Cross-cutting acceptance

| ID | Expected and observed | Result and fixture |
| --- | --- | --- |
| PRQ-01 | The offline Linux install and 22 tests with descendants made zero observed outgoing calls. Pip bound ::1. Live checks saw loopback only. A missing executable did not pass. | Pass for traced workflows, [trace.sh](../tools/trace.sh) and test_runner.Docker. Whole-host daemon tracing remains open. |
| PRQ-02 | Local hash-locked installation, help, version and both workflows succeeded without agent software in the fresh environment. | Pass, tools/smoke.py and test_media.test_inventory |
| PRQ-03 | Duplicate keys, oversize input, bad types, traversal, remote config, Git includes and symlinks were rejected. | Pass, test_verify.test_validation and test_boundaries |
| PRQ-04 | Verdict precedence, simultaneous failure and partial scope, invalid schemas, truncation, stream errors and restricted output matched the contract. | Pass, test_verify.test_contract, test_media and test_boundaries |
| PRQ-05 | Synthetic secrets and terminal controls stayed out of results and records. | Pass, test_runner.test_exit, test_store.test_evidence_privacy and test_boundaries.test_controlled_errors |
| PRQ-06 | Both payloads matched the SRS. YAML parsed with PyYAML 6.0.2. The stub checked one identical invocation, all six exits, launch failure, mismatches, spoofing and malformed results. | Pass for static fixtures, test_media.test_adapters. Live hosts pending. |
| PRQ-07 | The isolated process saw only loopback, a read-only source and the approved environment. Missing runner prevented a pass. | Pass for local fixtures, test_runner.test_exit and test_unavailable. Independent isolation review pending. |
| PRQ-08 | The 10,000-file measurement is below. Three forced input-limit runs were incomplete and created no evidence. The timeout removed the owned container. | Pass on development hardware, [benchmark.json](benchmark.json) and test_boundaries.test_input_limit. Reference host pending. |

## Measurement and limits

[Benchmark script](../tools/benchmark.py) created 100 MiB across 10,000 files and 20 synthetic passing records. It timed the installed verify process with five warm-ups and 30 measured invocations. The nearest-rank p95 was 2.273271 seconds and the slowest run took 2.926448 seconds. Peak child RSS was 52880 KiB. The exact snapshot, elapsed samples, kernel and Python version are in [benchmark.json](benchmark.json).

The environment was a four-CPU Docker quota on a Core i7-8650U host running Windows 11, with approximately 7.7 GiB available in the Linux VM. The fixture used local container storage. This result cannot certify the specified 16 GiB Linux SSD reference host. Runtime scales with bytes, file count and retained attempts. Purge expired evidence periodically. Worktree hashing streams data and Git revision reading uses bounded batches.

Windows CPython 3.12 used a 15.625 ms monotonic tick. Concurrent attempts could tie. The corrected high-resolution counter passed 20 consecutive repetitions of the eight-writer test with wall time fixed. A separate overlap fixture confirmed that another invocation's pass cannot hide the current invocation's failure.

## Release gates

macOS arm64, native Linux orchestration with the host Docker socket, the exact reference benchmark, independent isolation and release review, and live optional hosts remain unverified. Independent AssertGuard and DeployProof reports used fixtures, including rejection of plan-only results. No live compatibility claim is made. Confirm rights before redistribution as described in [the notices](NOTICE.md).

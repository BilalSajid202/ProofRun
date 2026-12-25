# Operator guide

## Trust and setup

Install from verified media following the README. Use an account with trusted absolute PATH entries, a private temporary directory outside the checkout, and a local filesystem supporting atomic directory rename and hard links. Keep config and evidence outside the project, private to their owner. Reject untrusted Git metadata at intake. Use a prepared local clone with no linked worktrees, alternates, remote mounts or partial object databases. For stronger separation, mount the candidate read-only under a dedicated runner account and protect the evidence against candidate writers.

The default config root is `%APPDATA%/proofrun` on Windows, `~/Library/Application Support/proofrun` on macOS and `$XDG_CONFIG_HOME/proofrun` or `~/.config/proofrun` on Linux. A trusted launcher can set absolute `PROOFRUN_CONFIG` and `PROOFRUN_STATE` directories. The default store is `~/.proofrun`. Give separate projects dedicated stores to avoid check ID collisions. Keep these settings under operator control.

Copy examples/profiles and examples/policies under the config root. Use examples/project as a separate Git repository for a smoke test. The all-zero image ID intentionally cannot launch. Replace it with the full ID from `docker image inspect --format "{{.Id}}" approved-local-image` after independently verifying the image, inventory and executable paths. The example assumes CPython and pytest. Never include credentials in the policy, image or snapshot. The policy covers the entire snapshot as the allowed input root. Only listed output paths and root Git metadata are omitted, including from the copy. Ignored files are inputs. Symlinks and submodules are unsupported.

## Policy

Names are lowercase tokens starting with a letter. Each profile selects WORKTREE or a full lowercase commit ID, a nonempty list of required checks, age in seconds (1–604800) and a policy. A policy has a version label, a content-addressed Linux image, a nonempty inventory of dependency labels, mandatory IDs, excluded output paths and a map of checks. The immutable image ID binds the interpreter and installed bytes. Reviewers can verify this pinned identity without having Docker installed. Changes to the policy or inventory invalidate evidence.

Checks require kind, absolute executable and arguments in argv, relative cwd and a non-secret environment label. Optional timeout defaults to 600 seconds (1–86400). Use exit only for builds and lint. For pytest, specify Python, -m, pytest, optional relative test paths and the exact tests array of node IDs. ProofRun invokes the interpreter in isolated mode through its bundled pytest observer, overrides addopts, disables plugin autoload and caching, and requires the exact collection, all three phases and no skips. No check may depend on another check's writes.

Independent assertguard and deployproof checks additionally require tool_version and a SHA-256 profile_digest. Arrange a trusted image-side adapter that executes the tool and exclusively writes /report/result.json. The required fields are schema_version (integer 1), lowercase product, operation ("run"), run_id and snapshot_digest from PROOFRUN_RUN_ID and PROOFRUN_SNAPSHOT, tool_version, profile_digest, coverage_complete (true) and verdict (PASS/0, FAIL/1 or REVIEW/5). Plan results and mismatches cannot pass. This contract requires validation with the actual tools.

## Execution boundary

Use a trusted local Linux x86-64 Docker Engine via the default Unix socket or Docker Desktop Linux engine via the Windows local pipe. No remote contexts. Images must support UID/GID 65534, /usr/bin/env and readable source files. The engine must enforce networking disabled, read-only root and /work, no capabilities, no privilege escalation, 128 processes, 1 GiB memory and a 128 MiB temporary filesystem. A fresh writable report directory is provided under /report. Use a quota-limited local temporary volume. The application environment includes fixed HOME, PATH, LANG and Python settings plus the run and snapshot IDs. Container output is discarded. A missing boundary or image cannot pass. Checks can still lie about their own behavior.

Limits include 64 KiB for profiles, policies and individual evidence records, 8 MiB for reports, 200,000 input files and 2 GiB of input bytes. Immutable Git revisions additionally limit each blob to 64 MiB. Git operations have a 60-second timeout, Docker management operations 30 seconds each. The configured check timeout applies to waiting for the started container. The recorder tracks wall-clock UTC Unix nanoseconds and monotonic durations. Snapshotting and evidence overhead are separate from command timing.

## Decisions and recovery

| Exit | Meaning | Codes and response |
| --- | --- | --- |
| 0 | PASS | All requested checks passed. |
| 1 | FAIL | PR_FAILED. Investigate the named check. Also inspect coverage. |
| 2 | INVALID | PR_INVALID. Fix CLI options, profile or input paths. |
| 3 | INCOMPLETE | PR_STALE, PR_MISSING, PR_PARTIAL, PR_UNAVAILABLE or SUMMARY_LIMIT. Restore prerequisites and rerun. For summary overflow review full local JSON. |
| 4 | ERROR | PR_INVALID_RECORD or PR_ERROR. Investigate storage, permissions and consistency. |
| 5 | REVIEW | PR_REVIEW. Resolve the independent advisory. |
| 130 | Interrupted | Inspect unfinished journals before retrying. |

Read full JSON for per-check status. Restricted JSON contains only schema_version, product, operation, verdict, coverage_complete, codes and finding_count. Reject unknown schemas, unexpected codes, missing fields, truncated output and inconsistent exits. A pass concerns only the requested operation. An empty purge preview has no bearing on release coverage.

Each attempt has a unique directory below v1/check-id. A start journal without a published result blocks reuse of earlier successes. A retry validates inputs anew. After a hard stop, inspect the local engine for orphaned containers before manual cleanup. Preserve original evidence when investigating corruption. Recover a known-good backup to a separate store or use an empty store and rerun. Never edit evidence to pass. Keep old environments and private backups for rollback. Unsupported versions are refused.

Preview completed records older than 30 days with `proofrun purge --profile release`. Delete only selected IDs with `proofrun purge --profile release --delete RUN_ID`, repeating the flag as needed. Active journals, foreign linked files and malformed records are ineligible.

## Optional adapters

Copy the .claude/skills/verify-evidence or .agents/skills/verify-evidence directory into the corresponding location of a trusted repository only if absent. Preserve host permissions. Invoke /verify-evidence in Claude Code or $verify-evidence in Codex explicitly. These static instructions use the same restricted verification command. For disconnected operation use the CLI unless the host is independently verified offline.

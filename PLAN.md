# ProofRun implementation plan

The baseline is [PR-SRS 1.0](ProofRun-SRS.md). Each milestone ends with local tests, a commit and a push to main.

1. Load policy outside the checkout, identify snapshots, evaluate evidence and implement verify with the output and exit contracts. Exercise invalid inputs, freshness and privacy.
2. Execute against a read-only snapshot in a network-disabled local Linux container. Account for pytest collection and actual execution. Test process and workspace failures.
3. Finalize concurrent attempts safely, preview and apply retention, and bind independent results to the same inputs. Exercise recovery and contention.
4. Build reproducible offline media, adapters and operator guidance. Install from the local bundle in a fresh environment.
5. Run the acceptance suite and benchmark, review logical bottlenecks and document evidence and open release gates.

A passing development test does not certify an untested target or substitute for independent release review.

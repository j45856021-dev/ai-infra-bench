# Evidence: trl-chunked-loss-precision

Run records for the ai-infra-bench task `trl-chunked-loss-precision`, linked from its pull request.

Revision 2 (task commit `f36fd31`, after the review of 2026-12-18) is in [`revision-2/`](revision-2/README.md). The records below are for the earlier revision `57bfbd7` and do not count toward the required runs.

- Task commit: `57bfbd772f29091ad7ae4504b98380ac2eaa7839` (task tree sha256 in `validation/task-tree.sha256`)
- Retained image: `sha256:8b3c56d352872815b694eb81bc8d188a9b17709a42ee3b9e9d87d748a282cd79`
- Harbor 0.22.0

## Contents

- `validation/`: `run_task_validation.sh` on the task commit.
  - `ci-summary.json` lists the cases and their expected rewards, and `run.log` is the full log.
  - `cases/<case>/` holds the Harbor `result.json`, `config.json` and `trial.log`, and the verifier outputs (`junit.xml`, `reward.json`, `reward.txt`, `test-stdout.txt`).
  - `probe-base.txt` and `probe-oracle.txt` are the verifier-output probe results.
- `trials/copilot-cli/`: runs 1–4 (GPT-6.1-sol ×2, Claude Opus 5.5 ×2) through Copilot CLI 1.0.117.
  - `trials.jsonl` and `batch.log` summarize the batch.
  - Each trial directory holds the Harbor result and config, the ATIF trajectory (`agent/trajectory.json`), the verifier outputs, and the collected submission (`artifacts/solution.patch`, `git-status.txt`, base and head commits).
- `trials/claude-code/`: runs 5–6 (Claude Opus 5.5 through Claude Code 2.1.332, subscription authentication), same layout.
- `diagnostics/echo-probe-summary.json`: both models were asked, through the same Copilot seat, to repeat 3.3 KB of TRL's public source verbatim. Neither was blocked.
- `diagnostics/random-concentrated/`: `rc_probe.py` rebuilds the inputs of `test_random_concentrated[False-0.0]`, runs a submission's `ChunkedDivergenceFunction` in-process and lists the entries outside the test's tolerance, with their exact mpmath values. `rcprobe-<run>.json` holds the result for the reference solution and for runs 1, 2, 5 and 6. All four runs miss the same 8 of 208 entries, and the reference solution misses none.
- `harness/`: the Harbor agent subclasses that upload the agent CLI binary from the host instead of installing it during setup, and the rollout and batch scripts.
- `alternative/alt-design.md`: design note for the `alt-center-first-residual` control.

## Not included

Raw agent CLI event logs (Copilot CLI JSONL, Claude Code stream JSON and session files) are not published because they carry account and harness configuration metadata, and they were not retained after the build host was deleted. The ATIF trajectories contain every model message, tool call and tool result. The files were scanned for credentials before publishing.

# Evidence: sglang-router-responses-api

Run records for the ai-infra-bench task `sglang-router-responses-api`, linked from its pull request.

- Validated task commit: `19128472b28aafe78dc79764334a41ef185b7542` (task tree sha256 in `validation/task-tree.sha256`). It corrects one assertion of the previously validated commit `59b44a5`; the earlier records are in this branch's history.
- Retained image: `sha256:5f3fa899871a4e1e104c14af960879ec4cd43c25d60a336e9be4cbe217986044`
- Harbor 0.22.0

## Contents

- `validation/`: `run_task_validation.sh` on the task tree of the validated commit.
  - `ci-summary.json` lists the cases and their expected rewards. `full.log` is the full log, and `full.start` and `full.end` hold its UTC start and end times.
  - `cases/<case>/` holds the Harbor `result.json`, `config.json` and `trial.log`, and the verifier outputs (`reward.json`, `reward.txt`, `test-stdout.txt`, `build.log`, and one output file per test under `tests/`).
  - `probe-base.txt` and `probe-oracle.txt` are the verifier-output probe results.
- `trials/copilot-cli/`: runs 1–3 (GPT-6.1-sol through Copilot CLI 1.0.117). `trials/claude-code/`: runs 4–5 (Claude Opus 5.5 through Claude Code 2.1.332, subscription authentication).
  - `trials.jsonl` summarizes each batch.
  - Each trial directory holds the Harbor result and config, the ATIF trajectory (`agent/trajectory.json`), the verifier outputs as the runs were first graded, and the collected submission (`artifacts/solution.patch`, `git-status.txt`, base and head commits).
- `trials/not-counted/`: a GPT-6.1-sol run that the host killed before its verifier ran (see its `NOTE.txt`).
- `regrade/`: saved submissions graded again with the verifier of the validated commit by `regrade5.sh`, offline, with a writable copy of the hidden tests as Harbor provides them.
  - All five counted runs, `prereview-run2-gpt` (the second GPT-6.1-sol run on the revision before the independent review), and the round-2 pilots `pilot-r2-gpt` and `pilot-r2-opus`.
  - `regrade.txt` lists each reward and failing test. Each directory holds the verifier's output (`run.out`, `logs/`). `task-tree.sha256` and `tests.sha256` identify the task tree and hidden tests used.
  - `patch-screen.txt` and `trajectory-screen.txt` come from the earlier regrade pass (`regrade3.sh`, `regrade4.sh`); the submissions and trajectories have not changed. `patch-screen.txt` screens the five counted submissions and `prereview-run2-gpt` for changes to tests, build scripts, cargo configuration, output and exits. `trajectory-screen.txt` counts verifier paths, GitHub API calls, network commands and upstream references in each trajectory of 2026-12-02, including runs not published here.
- `harness/`: the Harbor agent subclasses that upload the agent CLI binary from the host instead of installing it during setup, and the rollout and batch scripts.

## Not included

Raw agent CLI event logs (Copilot CLI JSONL, Claude Code stream JSON and session files) are kept privately because they carry account and harness configuration metadata. The ATIF trajectories contain every model message, tool call and tool result. The files were scanned for credentials before publishing.

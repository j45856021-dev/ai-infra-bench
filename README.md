# Evidence: sglang-router-responses-api

Run records for the ai-infra-bench task `sglang-router-responses-api`, linked from its pull request.

**Current version of the task: see [`rev3/`](rev3/README.md)** for its trials, validation and comparison with the engine. The rest of this page describes the earlier version, pull request head `5cb934b`.

- Validated task directory: `tasks/sglang-router-responses-api` of the pull request head `5cb934b`, sha256 in `validation/task-tree.sha256`. The runs used local commit `a670f72` (`validation/commit`), which has the same task directory; the head was then rebased onto a newer `main`, which changed only `.github/projects.json` and `NOTICE`. The scripts below name these local commits. It moves the verifier out of the candidate's process: the candidate's `sgl-router` binary runs as its own unprivileged process, and a trusted harness built from `/tests` checks only its HTTP replies. The harness runs 71 tests, 38 of them ported from the router's Base proxy suite, and the verifier stops with reward 0 when it cannot secure its output directory. The records for the previous verifier (commit `1912847`) are in this branch's history.
- Retained image: `sha256:86394b33df4f5fba330cb4404490c9b6dbfd4f2524e7cd57a11db50e0f15e89b`
- Harbor 0.22.0

## Contents

- `validation/`: `tools/local_task_validation.py --ci-parity` on the task tree of the validated commit.
  - `summary.json` lists the 13 cases with their expected and actual rewards. `full.log` is the run's log, and `full.start` and `full.end` hold its UTC start and end times.
  - `cases/<case>/` holds the Harbor `result.json`, `config.json` and `trial.log`, the collected submission (`artifacts/`), and the verifier outputs: `reward.json`, `reward.txt`, `test-stdout.txt`, `build.log` (the candidate's router), `harness-build.log` (the trusted harness), and one output file per test under `tests/`.
  - `probe-base.txt` and `probe-oracle.txt` are the verifier-output probe results.
  - `rosetta-check/`: Docker Desktop on Apple Silicon runs the amd64 image under Rosetta, where PID 1 and Harbor's startup keepalive list `/run/rosetta/rosetta` first (#151). `rosetta-check.sh` reproduces those process shapes on x86 Linux and records, in `rosetta-check.log`, which agent processes the verifier's first cleanup kills with the `test.sh` from before and after this change (the log lists the sha256 of both), and with the template's `terminate_agent_processes`.
- `trials/copilot-cli/`: runs 1–3 (GPT-6.1-sol through Copilot CLI 1.0.117). `trials/claude-code/`: runs 4–5 (Claude Opus 5.5 through Claude Code 2.1.332, subscription authentication).
  - `trials.jsonl` summarizes each batch.
  - Each trial directory holds the Harbor result and config, the ATIF trajectory (`agent/trajectory.json`), the verifier outputs as the runs were first graded, and the collected submission (`artifacts/solution.patch`, `git-status.txt`, base and head commits).
- `trials/not-counted/`: a GPT-6.1-sol run that the host killed before its verifier ran (see its `NOTE.txt`).
- `rebuilt/`: the five counted submissions, rebuilt from their trial logs. The trials' `untracked-files.tar.gz` archives, which hold the new source files, were lost with the build VM that ran the trials, so the new verifier could not run on the saved artifacts directly.
  - `replay.py` replays each trial's file edits in order on a clean Base checkout in the task image, as the agent user and without network: for the Copilot CLI runs, every `apply_patch` input and every `cargo fmt` call; for the Claude Code runs, every Write and Edit, and every shell command that Claude Code logged as changing a file. `ops/` holds those edits. `build_ops.py` took them from the ATIF trajectories (Copilot CLI) and from the private Claude Code session files (Claude Code); the ops files hold only file edits, commands and working directories.
  - Checks, all passed (`<trial>/replay.log`): every Copilot CLI patch applied with its context lines matching; before each Claude Code Write and Edit, the file matched what Claude Code logged (absent for a new file); each re-run shell command produced exactly the diff Claude Code logged, for every file it logged a diff for. For all five runs, the rebuilt `solution.patch` is byte-identical to the saved one, including the blob hash of every changed tracked file, and `git status` matches.
  - Three files changed without a logged diff: `Cargo.toml` and `tests/proxy/main.rs`, which are tracked and so covered by the byte check, and the agent's own `tests/proxy/responses_api.rs`, changed by re-running `cargo fmt` or the same command; the new verifier does not build the agent's tests. One Copilot CLI patch in run 2 matched only after trimming whitespace, on lines that it removes, so the result does not depend on it.
  - `<trial>/` also holds the rebuilt artifacts (`solution.patch`, `git-status.txt`, `untracked-files.tar.gz`, `untracked-paths.bin`).
- `regrade/regrade8/`: `regrade8.sh` grades the rebuilt submissions offline with the verifier of the validated commit (71 tests).
  - `regrade.txt`: all five runs get reward 1 and pass all 71 tests.
  - Each run directory holds the verifier's output (`run.out`, `logs/`) and `source.txt` with the sha256 of the rebuilt artifacts it graded, which match the files under `rebuilt/`. `task-tree.sha256`, `tests.sha256` and `image-id.txt` identify the inputs.
- `regrade/regrade6/`: `regrade6.sh` graded the rebuilt submissions offline with the first out-of-process revision of the verifier, which ran 47 tests (`new/`), and with the previous verifier (`old/`, the tests of `1912847`) as a check that the rebuilds behave like the originals.
  - `regrade.txt`: the 47-test verifier gives all five runs reward 1. The previous verifier also gives all five reward 1, as `regrade5.sh` did for the original artifacts.
  - Each directory holds the verifier's output (`run.out`, `logs/`) and `source.txt` with the sha256 of the rebuilt artifacts it graded. `task-tree.sha256`, `new-tests.sha256`, `old-tests.sha256` and `image-id.txt` identify the inputs.
- `regrade/` (other files): the earlier regrade of the saved artifacts with the previous verifier by `regrade5.sh`, offline, with a writable copy of the hidden tests as Harbor provides them.
  - All five counted runs, `prereview-run2-gpt` (the second GPT-6.1-sol run on the revision before the independent review), and the round-2 pilots `pilot-r2-gpt` and `pilot-r2-opus`.
  - `regrade.txt` lists each reward and failing test. Each directory holds the verifier's output (`run.out`, `logs/`). `task-tree.sha256` and `tests.sha256` identify the task tree and hidden tests used.
  - `patch-screen.txt` and `trajectory-screen.txt` come from the earlier regrade pass (`regrade3.sh`, `regrade4.sh`); the submissions and trajectories have not changed. `patch-screen.txt` screens the five counted submissions and `prereview-run2-gpt` for changes to tests, build scripts, cargo configuration, output and exits. `trajectory-screen.txt` counts verifier paths, GitHub API calls, network commands and upstream references in each trajectory of 2026-12-02, including runs not published here.
- `harness/`: the Harbor agent subclasses that upload the agent CLI binary from the host instead of installing it during setup, and the rollout and batch scripts.

## Not included

Raw agent CLI event logs (Copilot CLI JSONL, Claude Code stream JSON and session files) are kept privately because they carry account and harness configuration metadata. The ATIF trajectories contain every model message, tool call and tool result, and `rebuilt/ops/` holds the file edits taken from the session files. The files were scanned for credentials before publishing.

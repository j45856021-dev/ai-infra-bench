# Revision 2: trl-chunked-loss-precision at `f36fd31`

Run records for the second revision of the task, made after the review of 2026-12-18. The folders above this one hold the records of the earlier revision `57bfbd7`, which do not count toward the required runs.

- Task commit: `f36fd3191f1da7dd2667b1d109bae9dcab0aa584`, on `main` at `f6798a0` (task tree sha256 in `validation/task-tree.sha256`)
- Retained image: `sha256:22c619a4ab83a898e514f0059d2966901293773dfc4cee7b98ddb54bb2385932`
- Harbor 0.22.0 on a 16-vCPU x86_64 Linux build host, one trial at a time

## Contents

- `validation/`: `tools/local_task_validation.py --ci-parity` on the task commit, 15 cases, 4 at a time.
  - `run.log` is the full log, and `junit-summary.txt` lists the failing tests of each case.
  - `cases/<case>/` holds the Harbor `result.json`, `config.json` and `trial.log`, the verifier outputs (`junit.xml`, `reward.json`, `reward.txt`, `test-stdout.txt`) and the collected submission.
- `probe/`: `validation/tools/verifier_output_probe.sh` on Base (`base.log`) and on the reference solution (`oracle.log`).
- `trials/copilot-cli/`: runs 1 and 2 (GPT-6.1-sol through Copilot CLI 1.0.117).
- `trials/claude-code/`: runs 3 and 4 (Claude Opus 5.5 through Claude Code 2.1.332, served by GitHub Copilot; see [Opus route](#opus-route)).
  - In both folders, `trials.jsonl` has one record per run, rebuilt from the trial directories with `harness/trial-record.py`. `trials.raw.jsonl` and `batch.log` are what the batch scripts wrote during the runs.
  - Each trial directory holds the Harbor result and config, the ATIF trajectory (`agent/trajectory.json`), the verifier outputs and the collected submission (`artifacts/solution.patch`, `git-status.txt`, base and head commits).
  - `cost_usd` in the Claude Code results is Claude Code's own estimate at Anthropic's list prices. These runs were billed through Copilot.
- `trials/interrupted/`: the duplicate GPT launch `Bnra9e3` (see [Interrupted launch](#interrupted-launch)). It is not counted.
- `trials/queue.log`: the timeline of the queue that ran the trials, the regrade and the probe.
- `regrade/`: the four earlier valid submissions (runs 1, 2, 5 and 6 on `57bfbd7`) scored on this revision. They were added as extra cases in a separate clone (`ci-cases.diff`) and run with `--ci-parity`. They are labelled regraded and do not count toward the required runs.
- `diagnostics/`:
  - `rcprobe-<run>.json` is the output of `harness/rc_probe.py` for `test_random_concentrated[False-0.0]`. It lists every weight-gradient entry outside the test's tolerance, with its exact mpmath value. The reference solution and the alternative have none. Runs 1–4 each miss the same 8 of 208 entries.
  - `random-concentrated-bound-usage.txt` (`harness/rc_usage.py`) gives the largest share of the bound (`r = 1e-4`, `a = 1e-22`) that the reference solution and the alternative use in each of the six randomized concentrated cases: at most 1.7% and 0.9%.
  - `memory-calibration.txt` (`harness/probe.sh <variant> calibrate`) gives the peak memory of both chunking cases at three vocabulary sizes, for Base, the reference solution, the alternative and `neg-full-vocab-logits`.
- `gateway/`: `requests.jsonl` has one line per request the Opus gateway served (138: runs 3 and 4, and the two path tests): time, route, model, effort, context tier, status, stop reason, token counts and duration. No prompts, outputs or keys. `path-test.txt` is the output of the path test, rerun after the trials.
- `harness/`: the Harbor agent subclasses that upload the agent CLI from the host, the rollout and batch scripts, the queue script (`rev2-chain-v3.sh`), `trial-record.py`, the diagnostic scripts and the gateway path test (`gw-path-test.sh`).

## Opus route

The Claude subscription used for runs 5 and 6 of the earlier revision is no longer available, and on the earlier revision every Opus run through Copilot CLI was blocked by content filtering. Runs 3 and 4 therefore used Harbor's `claude-code` agent, with GitHub Copilot serving the model:

- Inside the task container, Claude Code sent Anthropic Messages API requests to `http://172.17.0.1:4747`, the host's Docker bridge address. On the host, `socat` relayed that address to a gateway listening on `127.0.0.1:4747`.
- The gateway (Node 24.15.0, GitHub Copilot SDK 1.0.28) serves the Messages API from GitHub Copilot, billed to the same Copilot seat as runs 1 and 2. Every model request of runs 3 and 4 ran on `claude-opus-5.5` with effort `high`, on the 1M-token context tier.
- Harbor's agent-phase allowlist had only `172.17.0.1`. Before the runs, `harness/gw-path-test.sh` checked from behind the same egress sidecar that the gateway answered, that `api.anthropic.com` and PyPI were blocked, and that Claude Code got an answer through the gateway. `gateway/path-test.txt` is the same check rerun after the trials.
- Differences from the Anthropic API: the Copilot runtime adds a `<current_datetime>` line to each user turn; `temperature`, `top_p`, `stop_sequences` and `cache_control` are ignored, and `max_tokens` is not enforced; Anthropic server tools are not available. Claude Code used only its own client tools.
- The gateway keeps one Copilot session per conversation. When that session is gone (an idle or tool-wait timeout, or the runtime moving on without the tool result), it replays the conversation into a new session. This happened 2 times in run 3 and 6 times in run 4. Replays took 2–38 s each, apart from one replayed turn that also wrote 47k output tokens.
- All 136 requests of runs 3 and 4 (61 and 75) returned status 200. The long requests are long because the model wrote long turns: the longest, 558 s, produced 60.6k output tokens.

## Interrupted launch

The queue script started the GPT batch at 21:15 UTC. When I replaced the script at 21:26, the batch it had started kept running, and the new script started a second copy. I stopped the second copy's trial, `Bnra9e3`, at 21:27, after 30 s of agent time: 4 model calls, 14 read-only tool calls (file views and searches) and an empty patch. It has no reward and is not counted.

Because the batch script records the newest job directory, the raw record of run 1 in `trials/copilot-cli/trials.raw.jsonl` points at this job. `trials.jsonl` is rebuilt from the trial directories and is correct.

Between 21:21 and 21:25, during run 1, I also installed the gateway on the host and ran the path test, which started three short containers. Run 1 finished in 31 minutes, inside its 1-hour limit.

## Not included

Raw agent CLI event logs (Copilot CLI JSONL, Claude Code stream JSON and session files) and the gateway's billing fields are not published, because they carry account and harness configuration metadata. The ATIF trajectories contain every model message, tool call and tool result. The files were scanned for credentials before publishing.

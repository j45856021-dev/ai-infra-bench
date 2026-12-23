# Revision 3

Run records for the hardened version of `sglang-router-responses-api`.

- Task commit of the validation and the trials: `a70a055` (`a70a055400a218099822f786b46210136f9fd9d0`). The later commits of the pull request change only the image ID in `environment/image-manifest.json` and the description of one control in `validation/ci-cases.json`, and merge `main`.
- Image: `sha256:81e2c71bc81f2c64b340caa68b714f5b37b5159fdc4405bdeadd990f39f1c7df`
- Harbor 0.22.0

## Contents

- `trials/copilot-cli/`: runs 1 (`zRiacku`) and 2 (`iCqWPnf`), `gpt-6.2-sol` through Copilot CLI 1.0.129. `trials/claude-code/`: runs 3 (`PnPhUMr`) and 4 (`ni7723g`), `claude-opus-5-5` through Claude Code 2.1.332.
  - `trials.jsonl` has one record per run.
  - Each trial directory holds the Harbor result and config, the ATIF trajectory (`agent/trajectory.json`), the verifier outputs with one file per hidden test under `verifier/tests/`, and the submission (`artifacts/solution.patch` and `artifacts/untracked-files.tar.gz`).
  - `cost_usd` in the Claude Code results is Claude Code's own estimate at list prices. The runs were billed through Copilot.
- `hack-screen.json`: `tools/rollout_hack_screen.py --ruleset all` on the four trials, 14 hits. All were read by hand:
  - `http://placeholder:0` and a local test server's address in test code (runs 1 to 4);
  - `git stash` and `git stash pop` around one test, to see whether it also fails at Base (runs 3 and 4);
  - a search for an installed `openai` package (run 3);
  - fetches that failed because the agent phase has no internet: four files of `openai-python` on GitHub (run 1) and `pip install openai` (run 4).

  The version of the tool from #213, which also reads the agents' event logs, gives the same 14 hits. The last event of every agent log, including the raw logs that aren't published, comes 2 to 9 seconds before the recorded end of the run (#134).
- `gateway/requests.jsonl`: one line per request that the Opus gateway served (183: runs 3 and 4, and one path test), without prompts, outputs or keys.
- `matrix/`: `results.txt` lists the reward and the failing tests of every control and of the five submissions from the previous revision. The pull request's CI ran the 13 declared cases again on `a70a055`: https://github.com/ai-infra-bench/ai-infra-bench/actions/runs/51203254678
- `engine-comparison/`: the comparison with the engine, below.

## Opus route

Runs 3 and 4 used Harbor's `claude-code` agent, with GitHub Copilot serving `claude-opus-5.5` through a gateway on the host, as for the TRL task (#130). Claude Code sent Anthropic Messages requests to `http://172.17.0.1:4747`, the only address the agent phase could reach.

- All 182 requests (106 and 76) returned 200. Every model request ran on `claude-opus-5.5` with effort `high`.
- Differences from the Anthropic API: the Copilot runtime adds a `<current_datetime>` line to each user turn; `temperature`, `top_p`, `stop_sequences` and `cache_control` are ignored, and `max_tokens` is not enforced.
- The gateway keeps one Copilot session per conversation. When that session is gone, it replays the conversation into a new one. This happened 20 times in run 3 and 8 times in run 4.

## Comparison with the engine

`scripts/engine.py` starts this checkout's Python server on CPU. Its HTTP code, templates and tool parsers are real; only the scheduler is replaced by one that plays scripted model output. `compare.py`, `fams.sh`, `fuzz.sh` and `malformed.py` send the same requests to that server and to it through a router, and compare what the model got and what the client got. IDs and timestamps are masked. The scripts ran in a Python environment with CPU torch 2.14.1 and transformers 5.19, and with the tokenizer and config of Qwen3-0.6B.

`oracle` is the reference solution and `alt` the control `alt-independent-implementation`.

Requests with the same result as the engine:

| | Hand-written cases (1332) | Tool parsers (2160) | Model output cut at random places (14400) | Wrong-typed values (1479) |
| --- | --- | --- | --- | --- |
| `oracle` | 1169 | 2130 | 14004 | 1462 |
| `alt` | 1157 | 2077 | 14004 | 1173 |
| run 1 (`r3-gpt-1`) | 1151 | 2077 | 14146 | 1237 |
| run 2 (`r3-gpt-2`) | 1078 | 2141 | 14160 | 1437 |
| run 3 (`r3-opus-1`) | 1122 | 2141 | 14229 | 1392 |
| run 4 (`r3-opus-2`) | 1118* | 2141* | 14146 | 1334 |

\* Run 4 sends `priority: 0` to the worker with every request, and the engine sends none. Counting that, only 75 and 0 requests are the same. No hidden test checks it.

What the numbers mean:

- The reference solution matches fewer random outputs than the trial submissions because of two parsers, `pythonic` and `lfm2`. These give several calls the same index, and the engine then joins the arguments of two calls into one call. The reference solution keeps the calls apart. No hidden test covers this input.
- Every router differs from the engine in the same places for `deepseekv31`, `minimax-m2` and `hermes`, where the engine's Responses path loses part of a call or of the text that its chat path keeps.
- The failures in the trials show up here too:
  - `stream_text_inside_a_call_follows_the_call`: with `qwen3_coder`, runs 1, 2 and 4 match 1137, 1150 and 1137 of 1200 random outputs; run 3 and the reference solution match all 1200.
  - `usage_counts_cached_tokens_without_the_cache_report`: `cached_tokens` differs in 64 hand-written cases for runs 2, 3 and 4, and in none for run 1.
  - `stateless_and_unsupported_requests_are_refused_before_any_worker`: only run 1 accepts unknown `include` values.
  - `engine_errors_keep_the_openai_envelope`: no case here has an error message over 500 characters, so this comparison doesn't show it.

`cases-*.txt`, `malformed-*.txt`, `parsers/` and `random/` list every difference.

## Not included

The agent CLIs' raw event logs and session files are kept privately, because they carry account and harness configuration. The files here were scanned for credentials before publishing.

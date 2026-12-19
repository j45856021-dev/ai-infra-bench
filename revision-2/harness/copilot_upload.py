"""Harbor agent: GitHub Copilot CLI uploaded from a host binary instead of installed over the network.

Harbor's built-in ``copilot-cli`` agent installs the CLI inside the trial container with
``curl -fsSL https://gh.io/copilot-install | bash``. That needs gh.io, github.com and the GitHub
release hosts during setup, and on a ``no-network`` task those hosts would then also be
reachable from the agent phase. This subclass keeps everything else from the built-in agent
(headless flags, ``--effort``, trajectory and ATIF conversion, session state) and uploads a
checksum-verified host copy of the release binary instead, so only the Copilot API hosts need
to be allowed for the agent phase: api.github.com for the startup token check, plus the API host
of the account's plan (``endpoints.api`` in ``/copilot_internal/user``, for example
api.individual.githubcopilot.com or api.enterprise.githubcopilot.com).

It also adds sandbox flags, recorded with every trial: the built-in GitHub MCP servers are
disabled (they would give the agent GitHub code search and upstream pull requests), the token is
removed from the agent's shell environment and masked in the JSON output, and the uploaded CLI
version stays fixed.

Usage (from the repository root, so the module resolves):

    PYTHONPATH=. uvx --from harbor==0.22.0 harbor run --path <task> \
        --agent tools.harbor_agents.copilot_upload:CopilotUpload --model claude-opus-5.5 \
        --ak reasoning_effort=high ...

Environment:
    COPILOT_CLI_BINARY    host path of the linux-x64 ``copilot`` binary from a
                          github/copilot-cli release (default ~/.ai-infra-bench/copilot)
    COPILOT_GITHUB_TOKEN  fine-grained PAT with the "Copilot Requests" permission; the
                          built-in agent passes it to the CLI process only
"""

from __future__ import annotations

import os
from pathlib import Path

from harbor.agents.installed.copilot_cli import CopilotCli
from harbor.environments.base import BaseEnvironment

_STAGED = "/installed-agent/copilot"
_TARGET = "/usr/local/bin/copilot"


class CopilotUpload(CopilotCli):
    SANDBOX_FLAGS = (
        "--disable-builtin-mcps --secret-env-vars=COPILOT_GITHUB_TOKEN "
        "--no-auto-update --disable-client-telemetry"
    )

    @staticmethod
    def name() -> str:
        return "copilot-cli-upload"

    def build_cli_flags(self) -> str:
        return f"{super().build_cli_flags()} {self.SANDBOX_FLAGS}".strip()

    async def install(self, environment: BaseEnvironment) -> None:
        source = Path(os.environ.get("COPILOT_CLI_BINARY", "~/.ai-infra-bench/copilot")).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"{source} not found: set COPILOT_CLI_BINARY to a copilot-linux-x64 binary")
        await environment.upload_file(source, _STAGED)
        # Root-owned so the agent cannot replace its own harness binary.
        await self.exec_as_root(
            environment,
            command=f"install -o root -g root -m 755 {_STAGED} {_TARGET} && rm -f {_STAGED}",
        )
        await self.exec_as_agent(environment, command="copilot --version")

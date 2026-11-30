"""Harbor agent: Claude Code uploaded from a host binary instead of installed over the network.

Harbor's built-in ``claude-code`` agent installs curl, nodejs, npm and procps with the image's
package manager, then runs the Claude Code bootstrap from downloads.claude.ai. A ``no-network``
task whose apt sources are a pinned Debian snapshot would need the mirror and the download host
during setup, and in Harbor's shared verifier mode those environment hosts stay reachable during
verification. This subclass keeps everything else from the built-in agent (headless flags,
``--effort``, session logs and ATIF conversion, API-key or subscription OAuth handling) and uploads
a checksum-verified host copy of the native linux-x64 binary instead, so the agent phase needs only
api.anthropic.com and the environment baseline stays no-network.

Usage (from the repository root, so the module resolves):

    PYTHONPATH=. uvx --from harbor==0.22.0 harbor run --path <task> \
        --agent tools.harbor_agents.claude_upload:ClaudeCodeUpload --model claude-opus-5-5 \
        --ak reasoning_effort=high --allow-agent-host api.anthropic.com ...

Environment:
    CLAUDE_CODE_BINARY        host path of the native linux-x64 ``claude`` binary
                              (default ~/.ai-infra-bench/claude)
    CLAUDE_CODE_BINARY_SHA256 expected sha256 of that binary; the upload is refused on mismatch
    CLAUDE_CODE_OAUTH_TOKEN   from ``claude setup-token``, with CLAUDE_FORCE_OAUTH=1 (subscription),
                              or ANTHROPIC_API_KEY; the built-in agent passes it to the CLI process
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from harbor.agents.installed.claude_code import ClaudeCode
from harbor.environments.base import BaseEnvironment

_STAGED = "/installed-agent/claude"
_TARGET = "/usr/local/bin/claude"


class ClaudeCodeUpload(ClaudeCode):
    @staticmethod
    def name() -> str:
        return "claude-code-upload"

    async def install(self, environment: BaseEnvironment) -> None:
        source = Path(os.environ.get("CLAUDE_CODE_BINARY", "~/.ai-infra-bench/claude")).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"{source} not found: set CLAUDE_CODE_BINARY to a native linux-x64 claude binary")
        expected = os.environ.get("CLAUDE_CODE_BINARY_SHA256", "").strip().lower()
        if not expected:
            raise ValueError("set CLAUDE_CODE_BINARY_SHA256 to the sha256 of the uploaded binary")
        actual = hashlib.sha256(source.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"{source} sha256 {actual} does not match CLAUDE_CODE_BINARY_SHA256 {expected}")
        await environment.upload_file(source, _STAGED)
        # Root-owned so the agent cannot replace its own harness binary.
        await self.exec_as_root(
            environment,
            command=f"install -o root -g root -m 755 {_STAGED} {_TARGET} && rm -f {_STAGED}",
        )
        await self.exec_as_agent(environment, command="claude --version")

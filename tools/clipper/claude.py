"""Ask Claude Code for one answer, with every tool off.

It runs under the login this computer's `claude` command already has, so there is no key
to keep here. The page's text is somebody else's: Claude gets it with no tools, no files
and no settings of ours, and its answer has to fit a schema.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

MODEL = os.environ.get("RECIPES_CLAUDE_MODEL", "sonnet")
TIMEOUT = 300
KEEP = ("HOME", "PATH", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR", "CLAUDE_CONFIG_DIR")


class ClaudeError(Exception):
    """Why there is no answer, in words for a person."""


def ask(system: str, prompt: str, schema: dict, *, model: str = MODEL) -> dict:
    command = shutil.which("claude")
    if command is None:
        raise ClaudeError("The claude command isn't installed, or isn't on this server's PATH.")
    args = [
        command, "-p", "--safe-mode", "--tools", "", "--strict-mcp-config", "--no-session-persistence",
        "--model", model, "--output-format", "json", "--json-schema", json.dumps(schema),
        "--system-prompt", system,
    ]  # fmt: skip
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    try:
        with tempfile.TemporaryDirectory() as empty:
            done = subprocess.run(
                args, input=prompt, capture_output=True, text=True, timeout=TIMEOUT, cwd=empty, env=env
            )
    except subprocess.TimeoutExpired as error:
        raise ClaudeError("Claude took too long. Try again.") from error
    try:
        reply = json.loads(done.stdout)
    except ValueError as error:
        said = (done.stderr or done.stdout).strip()[:300]
        raise ClaudeError(f"Claude gave no answer: {said or 'nothing was said'}") from error
    answer = reply.get("structured_output") if isinstance(reply, dict) else None
    if done.returncode or not isinstance(answer, dict) or reply.get("is_error"):
        said = str(reply.get("result") or "")[:300] if isinstance(reply, dict) else ""
        raise ClaudeError(f"Claude gave no answer: {said or 'nothing was said'}")
    return answer

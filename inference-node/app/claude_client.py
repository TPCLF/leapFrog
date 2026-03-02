from __future__ import annotations

import asyncio
import json
from typing import AsyncGenerator, Dict, Optional

from app.config import settings


class ClaudeClient:
    """Wraps the ``claude`` CLI.

    The binary is expected to live at ``settings.claude_bin`` (default
    ``~/.local/bin/claude``).  The client sends the payload JSON on stdin and
    parses a JSON blob from stdout.  This is intentionally generic; adjust the
    flags/format when you know the exact CLI interface.
    """

    def __init__(self, bin_path: Optional[str] = None) -> None:
        self.bin = bin_path or settings.claude_bin

    async def _run_cli(self, cmd: list[str], prompt: str) -> Dict:
        # send the prompt text on stdin, capture stdout JSON
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        out, err = await proc.communicate(prompt.encode("utf-8"))
        if proc.returncode != 0:
            raise RuntimeError(
                f"claude CLI exited {proc.returncode}: {err.decode('utf-8', errors='ignore')}"
            )
        try:
            return json.loads(out.decode("utf-8"))
        except json.JSONDecodeError as e:
            raise RuntimeError(f"failed to parse claude output: {e}\n{out.decode()}")

    async def generate(self, payload: Dict) -> Dict:
        # build command flags; use -p (print) for non-interactive output
        cmd = [self.bin, "-p", "--output-format", "json"]
        if settings.claude_model:
            cmd.extend(["--model", settings.claude_model])

        # the claude CLI does not accept structured payload, so we just send the
        # prompt text.  Additional fields (max_tokens, temperature, etc.) can be
        # passed via CLI flags if the binary supports them; consult the help and
        # add them here as needed.
        prompt_text = payload.get("prompt", "")

        data = await self._run_cli(cmd, prompt_text)

        # map common response fields into the unified format
        text = data.get("result") or data.get("assistant_response") or ""
        return {
            "text": text,
            "finish_reason": data.get("stop_reason") or data.get("finish_reason"),
            "usage": data.get("usage", {}),
            "raw": data,
        }

    async def stream_generate(self, payload: Dict) -> AsyncGenerator[str, None]:
        # stream-json output from Claude CLI produces one JSON object per line
        cmd = [self.bin, "-p", "--output-format", "stream-json"]
        if settings.claude_model:
            cmd.extend(["--model", settings.claude_model])

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        prompt_text = payload.get("prompt", "")
        proc.stdin.write(prompt_text.encode("utf-8") + b"\n")
        await proc.stdin.drain()

        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            token = data.get("partial_text") or data.get("token", "")
            done = data.get("done", False)
            yield json.dumps({"token": token, "done": done})
            if done:
                break

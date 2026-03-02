#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime

import httpx


def stream_prompt(base_url: str, payload: dict) -> None:
    with httpx.stream("POST", f"{base_url}/v1/chat/completions/stream", json=payload, timeout=None) as response:
        response.raise_for_status()
        for raw_line in response.iter_lines():
            if not raw_line or not raw_line.startswith("data: "):
                continue

            data = json.loads(raw_line[6:])
            token = data.get("token")
            if token:
                print(token, end="", flush=True)

            if data.get("done"):
                if token:
                    print()
                tool_calls = data.get("tool_calls") or []
                if tool_calls:
                    print("\nTool calls:")
                    print(json.dumps(tool_calls, indent=2))
                return


def non_stream_prompt(base_url: str, payload: dict) -> None:
    response = httpx.post(f"{base_url}/v1/chat/completions", json=payload, timeout=180)
    response.raise_for_status()
    body = response.json()
    print(body.get("output_text", ""))
    tool_calls = body.get("tool_calls") or []
    if tool_calls:
        print("\nTool calls:")
        print(json.dumps(tool_calls, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Send a prompt to the model through the orchestrator API")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--conversation-id", default=f"lan-manual-{datetime.now().strftime('%Y%m%d')}")
    parser.add_argument("--prompt", help="Prompt text. If omitted, you will be asked interactively.")
    parser.add_argument("--system-prompt", help="Optional system prompt for this request.")
    parser.add_argument("--stream", action="store_true", help="Use orchestrator streaming endpoint.")
    args = parser.parse_args()

    prompt = args.prompt if args.prompt is not None else input("Prompt> ").strip()
    if not prompt:
        raise SystemExit("Prompt is required.")

    payload = {
        "conversation_id": args.conversation_id,
        "user_input": prompt,
        "tools": [],
        "stream": args.stream,
    }
    if args.system_prompt:
        payload["system_prompt"] = args.system_prompt

    if args.stream:
        stream_prompt(args.base_url, payload)
    else:
        non_stream_prompt(args.base_url, payload)


if __name__ == "__main__":
    main()

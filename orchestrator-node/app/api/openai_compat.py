from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict, List, Tuple

from app.schemas import ChatRequest, ChatResponse, ToolDef


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: List[str] = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                chunks.append(str(part.get("text", "")))
        return "\n".join([c for c in chunks if c]).strip()
    if content is None:
        return ""
    return str(content)


def _tool_defs_from_openai(tools: Any) -> List[ToolDef]:
    if not isinstance(tools, list):
        return []

    converted: List[ToolDef] = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        if tool.get("type") != "function":
            continue
        fn = tool.get("function", {})
        if not isinstance(fn, dict):
            continue
        name = fn.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        converted.append(
            ToolDef(
                name=name,
                description=str(fn.get("description", "")),
                input_schema=fn.get("parameters", {"type": "object", "properties": {}}),
            )
        )
    return converted


def _messages_to_prompt_parts(messages: List[dict]) -> Tuple[str, str | None]:
    system_parts: List[str] = []
    history_lines: List[str] = []
    latest_user_input = ""

    for idx, msg in enumerate(messages):
        role = str(msg.get("role", "user"))
        content = _content_to_text(msg.get("content"))
        name = msg.get("name")

        if role == "system":
            if content:
                system_parts.append(content)
            continue

        if role == "user":
            latest_user_input = content or latest_user_input

        if idx < len(messages) - 1:
            if role == "assistant" and isinstance(msg.get("tool_calls"), list):
                tc = json.dumps(msg.get("tool_calls", []), ensure_ascii=False)
                history_lines.append(f"[assistant] tool_calls={tc}")
            if content:
                if role == "tool":
                    tool_name = str(name or msg.get("tool_call_id") or "tool")
                    history_lines.append(f"[tool:{tool_name}] {content}")
                else:
                    history_lines.append(f"[{role}] {content}")

    if not latest_user_input:
        last_content = _content_to_text(messages[-1].get("content", "")) if messages else ""
        latest_user_input = last_content or "Please continue."

    base_system = "\n\n".join(system_parts).strip()
    if history_lines:
        history_block = "Client-provided prior context:\n" + "\n".join(history_lines)
        system_prompt = f"{base_system}\n\n{history_block}".strip() if base_system else history_block
    else:
        system_prompt = base_system or None

    return latest_user_input, system_prompt


def openai_chat_to_internal(payload: Dict[str, Any]) -> Tuple[ChatRequest, Dict[str, Any]]:
    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("OpenAI chat request must include a non-empty 'messages' list.")

    user_input, system_prompt = _messages_to_prompt_parts(messages)
    conversation_id = str(payload.get("conversation_id") or payload.get("user") or f"openai-{uuid.uuid4().hex[:12]}")

    request = ChatRequest(
        conversation_id=conversation_id,
        user_input=user_input,
        system_prompt=system_prompt,
        tools=_tool_defs_from_openai(payload.get("tools", [])),
        stream=bool(payload.get("stream", False)),
        max_tokens=payload.get("max_tokens"),
        temperature=payload.get("temperature"),
        top_p=payload.get("top_p"),
    )

    meta = {
        "request_id": f"chatcmpl-{uuid.uuid4().hex}",
        "created": int(time.time()),
        "model": str(payload.get("model") or "local-orchestrator"),
    }
    return request, meta


def _openai_tool_calls(tool_calls: List[Any]) -> List[Dict[str, Any]]:
    rendered: List[Dict[str, Any]] = []
    for call in tool_calls:
        rendered.append(
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": json.dumps(call.arguments, ensure_ascii=False),
                },
            }
        )
    return rendered


def internal_to_openai_response(response: ChatResponse, meta: Dict[str, Any]) -> Dict[str, Any]:
    usage = response.raw_model_payload.get("inference", {}).get("usage", {}) if response.raw_model_payload else {}
    prompt_tokens = int(usage.get("prompt_tokens", 0))
    completion_tokens = int(usage.get("completion_tokens", 0))

    message: Dict[str, Any] = {"role": "assistant", "content": response.output_text}
    if response.tool_calls:
        message["tool_calls"] = _openai_tool_calls(response.tool_calls)

    finish_reason = "tool_calls" if response.tool_calls else "stop"
    return {
        "id": meta["request_id"],
        "object": "chat.completion",
        "created": meta["created"],
        "model": meta["model"],
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def openai_models_response(default_model: str | None) -> Dict[str, Any]:
    model_id = default_model or "local-orchestrator"
    now = int(time.time())
    return {
        "object": "list",
        "data": [
            {
                "id": model_id,
                "object": "model",
                "created": now,
                "owned_by": "local-lan",
            }
        ],
    }

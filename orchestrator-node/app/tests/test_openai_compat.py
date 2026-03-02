from __future__ import annotations

from app.api.openai_compat import internal_to_openai_response, openai_chat_to_internal
from app.schemas import ChatResponse, ToolCall


def test_openai_chat_to_internal_maps_messages_and_tools() -> None:
    payload = {
        "model": "local-orchestrator",
        "messages": [
            {"role": "system", "content": "You are helpful."},
            {"role": "assistant", "content": "Hi."},
            {"role": "user", "content": "List files."},
        ],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": "Read a file",
                    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
                },
            }
        ],
        "temperature": 0.1,
        "stream": False,
        "user": "conv-123",
    }

    req, meta = openai_chat_to_internal(payload)
    assert req.conversation_id == "conv-123"
    assert req.user_input == "List files."
    assert req.system_prompt is not None and "You are helpful." in req.system_prompt
    assert len(req.tools) == 1
    assert req.tools[0].name == "read_file"
    assert meta["model"] == "local-orchestrator"


def test_internal_to_openai_response_renders_tool_calls() -> None:
    internal = ChatResponse(
        conversation_id="conv-123",
        output_text="I'll inspect it.",
        tool_calls=[ToolCall(id="call_1", name="read_file", arguments={"path": "README.md"})],
        raw_model_payload={"inference": {"usage": {"prompt_tokens": 10, "completion_tokens": 7}}},
    )
    out = internal_to_openai_response(
        internal,
        {"request_id": "chatcmpl_1", "created": 123, "model": "local-orchestrator"},
    )

    assert out["object"] == "chat.completion"
    assert out["choices"][0]["finish_reason"] == "tool_calls"
    assert out["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "read_file"
    assert out["usage"]["total_tokens"] == 17

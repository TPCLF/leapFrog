from __future__ import annotations

import json
from typing import Any, AsyncGenerator, Dict

from fastapi import APIRouter, Depends
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from app.schemas import ChatRequest, ChatResponse
from app.api.openai_compat import (
    internal_to_openai_response,
    openai_chat_to_internal,
    openai_models_response,
)
from app.services.orchestrator_service import OrchestratorService

router = APIRouter()


def get_orchestrator() -> OrchestratorService:
    from app.main import orchestrator_service

    return orchestrator_service


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "orchestrator"}


@router.get("/v1/models")
async def list_models(
    orchestrator: OrchestratorService = Depends(get_orchestrator),
) -> Dict[str, Any]:
    return openai_models_response(orchestrator.default_model)


async def _openai_stream(
    orchestrator: OrchestratorService,
    request: ChatRequest,
    meta: Dict[str, Any],
) -> AsyncGenerator[str, None]:
    sent_role = False

    async for event in orchestrator.chat_stream(request):
        if not event.startswith("data: "):
            continue
        try:
            payload = json.loads(event[6:].strip())
        except json.JSONDecodeError:
            continue

        token = payload.get("token", "")
        if token:
            delta: Dict[str, Any] = {"content": token}
            if not sent_role:
                delta["role"] = "assistant"
                sent_role = True
            chunk = {
                "id": meta["request_id"],
                "object": "chat.completion.chunk",
                "created": meta["created"],
                "model": meta["model"],
                "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
            }
            yield f"data: {json.dumps(chunk)}\n\n"

        if payload.get("done"):
            tool_calls = payload.get("tool_calls") or []
            if tool_calls:
                rendered_calls = []
                for call in tool_calls:
                    rendered_calls.append(
                        {
                            "id": str(call.get("id", "")),
                            "type": "function",
                            "function": {
                                "name": str(call.get("name", "")),
                                "arguments": json.dumps(call.get("arguments", {}), ensure_ascii=False),
                            },
                        }
                    )
                tool_chunk = {
                    "id": meta["request_id"],
                    "object": "chat.completion.chunk",
                    "created": meta["created"],
                    "model": meta["model"],
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"tool_calls": rendered_calls},
                            "finish_reason": None,
                        }
                    ],
                }
                yield f"data: {json.dumps(tool_chunk)}\n\n"

            finish_chunk = {
                "id": meta["request_id"],
                "object": "chat.completion.chunk",
                "created": meta["created"],
                "model": meta["model"],
                "choices": [
                    {
                        "index": 0,
                        "delta": {},
                        "finish_reason": "tool_calls" if tool_calls else "stop",
                    }
                ],
            }
            yield f"data: {json.dumps(finish_chunk)}\n\n"
            yield "data: [DONE]\n\n"
            return


@router.post("/v1/chat/completions")
async def chat_completion(
    request: Request,
    orchestrator: OrchestratorService = Depends(get_orchestrator),
) -> Any:
    try:
        payload = await request.json()
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc

    if isinstance(payload, dict) and "messages" in payload:
        try:
            internal_req, meta = openai_chat_to_internal(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if internal_req.stream:
            return StreamingResponse(_openai_stream(orchestrator, internal_req, meta), media_type="text/event-stream")

        internal_resp = await orchestrator.chat(internal_req)
        return JSONResponse(content=internal_to_openai_response(internal_resp, meta))

    try:
        internal_req = ChatRequest.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc
    return await orchestrator.chat(internal_req)


@router.post("/v1/chat/completions/stream")
async def chat_completion_stream(
    request: ChatRequest,
    orchestrator: OrchestratorService = Depends(get_orchestrator),
) -> StreamingResponse:
    return StreamingResponse(orchestrator.chat_stream(request), media_type="text/event-stream")

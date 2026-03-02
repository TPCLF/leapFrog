# Orchestrator Node Project

This project is the **context/orchestration node** for a two-node LLM co-op system.

## Responsibilities
- Manage conversation memory (SQLite + embeddings)
- Assemble prompts with recent history + semantic recall + summary
- Enforce Claude-Code compatible JSON response contract
- Parse tool calls from model JSON output
- Call inference node for generation (sync or streaming)
- Persist user/assistant turns and rolling summaries

## API
- `GET /health`
- `GET /v1/models` (OpenAI-compatible)
- `POST /v1/chat/completions`
- `POST /v1/chat/completions/stream` (SSE)

`POST /v1/chat/completions` accepts both:
- legacy internal payload (`conversation_id`, `user_input`, `tools`, ...)
- OpenAI-style payload (`model`, `messages`, `tools`, `stream`, ...)

## Claude-Code JSON Contract
Model should return JSON:
```json
{
  "assistant_response": "text for Claude-Code",
  "tool_calls": [
    {
      "id": "call_1",
      "name": "read_file",
      "arguments": {"path": "src/main.py"}
    }
  ]
}
```
If no tools are needed, return `"tool_calls": []`.

## Folder Structure
```text
orchestrator-node/
  app/
    api/routes.py
    core/config.py
    services/
      claude_json.py
      embedding_service.py
      inference_client.py
      memory_service.py
      orchestrator_service.py
      prompt_builder.py
      summarizer.py
    schemas/chat.py
    tests/
  config/orchestrator.example.yaml
  data/
  scripts/e2e_prompt_test.py
  scripts/verify_memory_update.py
  scripts/run_local.sh
  Dockerfile
  docker-compose.yml
```

## Run (Docker)
1. Copy `.env.example` to `.env` and set `INFERENCE_BASE_URL`.
   For a separate inference node running Claude Code, make sure the URL
   points at that machine (e.g. `http://192.168.50.2:9000`).
2. Start:
```bash
docker compose up --build
```

## Prerequisites

- **Python 3.11+** (or a compatible 3.x release)
- The `venv` module (`python3-venv` package on many Linux distributions)

> ⚠️ The orchestrator-node is designed to run inside a dedicated Python virtual
> environment. Creating one isolates dependencies and prevents conflicts with
> system packages.

## Run (Local)
```bash
# from the project root or inside orchestrator-node/
python3 -m venv .venv            # create a local virtual environment
source .venv/bin/activate        # activate it in your shell
pip install -r requirements.txt  # install dependencies
cp .env.example .env             # configure environment variables

# make sure the data directory exists and point the DB at it
mkdir -p data
# optional: override default path in .env if you want a local file
# ORCH_DB_PATH=./data/memory.db

./scripts/run_local.sh           # start the FastAPI server
```

## Test Script (orchestrator -> inference)
Non-streaming:
```bash
python scripts/e2e_prompt_test.py --base-url http://127.0.0.1:8000
```
Streaming:
```bash
python scripts/e2e_prompt_test.py --base-url http://127.0.0.1:8000 --stream
```
Verify memory update after request:
```bash
python scripts/verify_memory_update.py --base-url http://127.0.0.1:8000 --db-path ./data/memory.db
python scripts/verify_memory_update.py --base-url http://127.0.0.1:8000 --db-path ./data/memory.db --stream
```

python scripts/prompt_orchestrator.py --base-url http://192.168.50.1:8000

OpenAI-style example:
```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "local-orchestrator",
    "messages": [{"role":"user","content":"hello"}],
    "stream": false
  }' | jq
```

## Hardware Notes (Current Orchestrator)
Target: i7-3770S, 16GB RAM, GTX 960 4GB
- Keep orchestrator lightweight and CPU-focused.
- Offload all generation to inference node.
- Use small embedding dimension (`384`) to limit memory overhead.

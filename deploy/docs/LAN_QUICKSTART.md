# LAN Quick Start (Before Deploy)

Use this flow to connect orchestrator and inference hosts before enabling systemd services.

## 1) Wire and verify network
On both machines:
```bash
ip -4 addr show
ip route
```
Confirm both are on the same subnet (example: `192.168.50.x/24`).

> **Example IP assignment**
> - orchestrator host: `192.168.50.1`
> - inference host:  `192.168.50.2`
>
> You can also add friendly hostnames via `/etc/hosts`:
> ```text
> 192.168.50.1 orchestrator-node
> 192.168.50.2 inference-node
> ```

## 2) Set LAN IP targets in env files
Edit:
- `/home/user/leapFrog/deploy/env/orchestrator.lan.env` (set `INFERENCE_BASE_URL` to `http://192.168.50.2:9000`)
- `/home/user/leapFrog/deploy/env/inference.lan.env`

Minimum required edits:
- `INFERENCE_BASE_URL=http://<inference_ip>:9000`
- `LLAMA_MODEL_PATH=<absolute model path on inference host>`
- `LLAMA_CPP_SERVER_BIN=<llama-server binary path>`

## 3) Prepare both nodes (no systemd yet)
On orchestrator host:
```bash
cd /home/user/leapFrog
./deploy/scripts/prepare_node.sh orchestrator
```

On inference host:
```bash
cd /home/user/leapFrog
./deploy/scripts/prepare_node.sh inference
```

## 4) Start both services manually for LAN validation
On inference host:
```bash
cd /home/user/leapFrog/inference-node
source .venv/bin/activate
./scripts/run_inference_api.sh
```

If `AUTO_LAUNCH_LLAMA=false`, start llama.cpp separately:
```bash
cd /home/user/leapFrog/inference-node
./scripts/run_llama_server.sh
```

On orchestrator host:
```bash
cd /home/user/leapFrog/orchestrator-node
source .venv/bin/activate
./scripts/run_local.sh
```

## 5) Validate cross-node connectivity
From either host:
```bash
cd /home/user/leapFrog
./deploy/scripts/check_lan_connectivity.sh <orchestrator_ip> <inference_ip>
```

Run an end-to-end prompt through the **orchestrator** (this sends a request to `http://<orchestrator_ip>:8000/v1/chat/completions` which in turn calls the inference host):

```bash
cd /home/user/leapFrog/orchestrator-node
python scripts/e2e_prompt_test.py --base-url http://<orchestrator_ip>:8000
```
(you can also curl the orchestrator directly if you prefer):

```bash
curl -s http://<orchestrator_ip>:8000/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -d '{"conversation_id":"test","user_input":"hello","stream":false,"tools":[]}' | jq
```

Verify that the orchestrator is persisting conversation state:

```bash
python scripts/verify_memory_update.py --base-url http://<orchestrator_ip>:8000 --db-path ./data/memory.db
```

These two scripts exercise the full two‑node path (orchestrator →
inference → model) and are the canonical way to confirm the
orchestrator is working properly.

## 6) Deploy with one command per node type
After LAN validation passes:

On orchestrator host:
```bash
cd /home/user/leapFrog
./deploy/scripts/bootstrap.sh orchestrator
```

On inference host (single-service mode):
```bash
cd /home/user/leapFrog
./deploy/scripts/bootstrap.sh inference
```

On inference host (split mode: dedicated llama-server service):
```bash
cd /home/user/leapFrog
./deploy/scripts/bootstrap.sh inference-split
```

For full command reference, see `/home/user/leapFrog/deploy/docs/DEPLOY_COMMANDS.md`.

## 7) Optional: exercise the inference model directly

Once the LAN quick‑start has run through step 6 and both services are
up (orchestrator on port 8000, inference API on port 9000) you can send
prompts straight to the backend to make sure the model itself is
responding.

On the inference host,

```bash
cd /home/user/leapFrog/inference-node
# non‑streaming query (smoke test script bundled with the repo)
python tests/smoke_generate.py --base-url http://127.0.0.1:9000

# or stream tokens:
python tests/smoke_generate.py --stream --base-url http://127.0.0.1:9000
```

You can also hit the HTTP endpoint manually with `curl`:

```bash
curl -s http://127.0.0.1:9000/generate \
    -H 'Content-Type: application/json' \
    -d '{"prompt":"hello world","max_tokens":10}' | jq
```

These calls exercise whichever backend the inference API is configured
with (llama.cpp or the `claude` CLI) and return the raw generation JSON.

> **Note:** the orchestrator scripts (`e2e_prompt_test.py` /
> `verify_memory_update.py`) exercise the full two‑node path; the above
> commands only hit the inference service itself.

## 8) Prompt the model from orchestrator host (interactive)

If you want to type a prompt directly from the orchestrator machine and
send it through the full orchestrator -> inference -> llama.cpp path:

```bash
cd /home/user/leapFrog/orchestrator-node
source .venv/bin/activate
python scripts/prompt_orchestrator.py --base-url http://<orchestrator_ip>:8000
```

This opens a `Prompt>` input in your shell and prints the model reply.

You can also run a one-shot prompt without interactive input:

```bash
python scripts/prompt_orchestrator.py \
  --base-url http://<orchestrator_ip>:8000 \
  --prompt "Give me a 3-step LAN debugging checklist."
```

For token streaming output:

```bash
python scripts/prompt_orchestrator.py \
  --base-url http://<orchestrator_ip>:8000 \
  --stream
```

## 9) Use OpenAI-style API calls on orchestrator

The orchestrator now accepts standard OpenAI Chat Completions payloads
at the same endpoint (`/v1/chat/completions`) in addition to the
legacy internal payload format.

List models:

```bash
curl -s http://<orchestrator_ip>:8000/v1/models | jq
```

Non-streaming OpenAI-style request:

```bash
curl -s http://<orchestrator_ip>:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "local-orchestrator",
    "messages": [
      {"role": "system", "content": "You are a coding assistant."},
      {"role": "user", "content": "Write a bash one-liner to show open TCP ports."}
    ],
    "stream": false,
    "temperature": 0.2
  }' | jq
```

Streaming OpenAI-style request:

```bash
curl -N http://<orchestrator_ip>:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "local-orchestrator",
    "messages": [{"role": "user", "content": "hello from openai stream"}],
    "stream": true
  }'
```

To run inference via local Claude Code on the inference host instead of
llama.cpp, set in `/home/user/leapFrog/inference-node/.env`:

```bash
USE_CLAUDE=true
CLAUDE_BIN=/home/user/.local/bin/claude
# optional
CLAUDE_MODEL=<your_local_model_name>
```

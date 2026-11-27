# qwen-local-llm

A minimal, self-hosted local LLM chat client powered by **Ollama** and **Python** inside **Docker Compose**.

The stack runs two isolated containers on a shared Docker Compose bridge network:

- **`ollama`** (`ollama/ollama:latest`) -- Serves the local model inference API on port `11434` and persists downloaded weights in a named Docker volume (`ollama_data`).
- **`python-client`** (`python:3.12-slim`) -- A zero-dependency interactive CLI written exclusively with the Python standard library (`urllib.request`, `json`, `os`, `sys`, `time`), running as a non-root user (`appuser`).

No external Python packages, cloud API keys, or orchestration frameworks are required.

---

## Key Features

- **Zero External Dependencies** -- Built solely on the Python 3.12 standard library.
- **Persistent Model Storage** -- Model weights are stored in the `ollama_data` Docker volume and survive container restarts and removals.
- **Health-Gated Startup** -- `python-client` waits on Docker Compose `service_healthy` status and additionally polls `/api/tags` before starting the chat loop.
- **Pre-Flight Model Verification** -- Validates that the configured `OLLAMA_MODEL` tag is available locally before accepting prompts, providing exact pull instructions if missing.
- **Multi-Turn Conversation History** -- Maintains session message context (`user` and `assistant` roles) in memory and rolls back failed turns cleanly on HTTP, network, or parsing errors.
- **Environment-Driven Configuration** -- Model tags, API endpoints, and timeouts are configured via `.env` without editing application code.
- **Non-Root Container Execution** -- `python-client` runs under a dedicated unprivileged `appuser` account with unbuffered stdout (`PYTHONUNBUFFERED=1`).

---

## Architecture

Both services communicate over the default Docker Compose network using container DNS (`http://ollama:11434`), while port `11434` is also published to the host for direct API inspection if needed.

```mermaid
flowchart LR
    User["Host Terminal (stdin / stdout)"] -->|"docker compose run --rm python-client"| Client["python-client Container (python:3.12-slim, appuser)"]
    Client -->|"GET /api/tags (Readiness & Model Check)"| Ollama["ollama Container (ollama/ollama:latest, :11434)"]
    Client -->|"POST /api/chat (stream: false)"| Ollama
    Ollama <-->|"Read / Persist Model Weights"| Volume[("Docker Volume: ollama_data (/root/.ollama)")]
    Host["Host Machine (:11434)"] -.->|"Optional Port Mapping"| Ollama
```

---

## Client Execution Flow

The diagram below illustrates the startup validation and interactive chat lifecycle implemented in `app.py`:

```mermaid
flowchart TD
    Start(["Start app.py"]) --> Config["Read & Validate OLLAMA_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT"]
    Config -->|"Missing or Invalid Config"| ExitErr(["Exit with Error (Code 1)"])
    Config -->|"Valid Config"| Poll["Poll GET /api/tags (up to 15 attempts, 2s delay)"]
    Poll -->|"Unreachable after 15 attempts"| ExitErr
    Poll -->|"200 OK (Model Registry)"| CheckModel{"Is OLLAMA_MODEL installed?"}
    CheckModel -->|"No"| PrintPull["Print docker compose exec pull command"] --> ExitErr
    CheckModel -->|"Yes"| Banner["Print Session Banner & Initialize messages[]"]
    Banner --> Prompt["Read User Input (You:)"]
    Prompt -->|"Empty Input"| Prompt
    Prompt -->|"exit / EOF / Ctrl+C"| Quit(["Exit Session"])
    Prompt -->|"Prompt Text"| AppendUser["Append user message to messages[]"]
    AppendUser --> ChatReq["POST /api/chat (stream: false)"]
    ChatReq -->|"HTTP / Network / Parse Error"| Rollback["Pop last user message & Print error"] --> Prompt
    ChatReq -->|"Success"| Extract["Read message.content (fallback to message.thinking)"]
    Extract --> AppendAsst["Print reply & Append assistant message"] --> Prompt
```

---

## Project Structure

```text
qwen-local-llm/
├── app.py               # Interactive Python terminal client (stdlib HTTP/JSON)
├── Dockerfile           # Python 3.12-slim image with non-root appuser
├── docker-compose.yml   # Defines ollama and python-client services and ollama_data volume
├── .env.example         # Environment variable template
├── .gitignore           # Ignores .env, virtual environments, and Python cache artifacts
└── README.md            # Documentation and operational guide
```

---

## Prerequisites

- **Git**
- **Docker Engine** and **Docker Compose v2** (`docker compose`)
  - **Windows 10/11**: Docker Desktop with the **WSL 2** backend enabled.
  - **Linux**: Docker Engine + Docker Compose plugin (plus **NVIDIA Container Toolkit** if enabling GPU acceleration).
  - **macOS**: Docker Desktop.

---

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/shubhangpatil/qwen-local-llm.git
cd qwen-local-llm
```

### 2. Create the Environment File

**Linux / macOS / Git Bash:**

```bash
cp .env.example .env
```

**Windows PowerShell:**

```powershell
Copy-Item .env.example .env
```

**Windows Command Prompt (`cmd.exe`):**

```bat
copy .env.example .env
```

### 3. Build and Start the Ollama Service

```bash
docker compose build python-client
docker compose up -d ollama
```

Confirm the `ollama` container reports `healthy` before pulling a model:

```bash
docker compose ps
```

### 4. Pull the Model (One-Time Download)

Pull the default model configured in `.env` into the persistent `ollama_data` volume:

```bash
docker compose exec ollama ollama pull qwen3.8:27b
```

Verify the model is stored locally:

```bash
docker compose exec ollama ollama list
```

### 5. Run the Interactive Python Client

```bash
docker compose run --rm python-client
```

Enter prompts at `You:` and press `Enter`. Type `exit` (or press `Ctrl+C`) to end the session.

---

## Configuration

All runtime settings are injected into `python-client` via `docker-compose.yml` from `.env`:

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `OLLAMA_MODEL` | Yes | `qwen3.8:27b` (in `.env.example`) | Exact Ollama model tag to verify and query. Compose fails fast if unset. |
| `OLLAMA_URL` | No | `http://ollama:11434/api/chat` | Internal Docker Compose chat endpoint. Keep the `ollama` hostname rather than `localhost`. |
| `OLLAMA_TIMEOUT` | No | `300` | HTTP request timeout in seconds (must be a positive integer). Increase if running large models on CPU. |

### Switching Models

1. Update `OLLAMA_MODEL` in `.env` (for example, `qwen3.8:27b-q4_K_M` or a smaller model suitable for your system memory).
2. Pull the selected tag into Ollama:
   ```bash
   docker compose exec ollama ollama pull <model-tag>
   ```
3. Launch the client:
   ```bash
   docker compose run --rm python-client
   ```

---

## Hardware and Model Sizing

The default configuration targets [`qwen3.8:27b`](https://ollama.com/library/qwen3.8). Ensure your host meets the memory requirements for the selected quantization:

| Model Tag | Approximate Download Size | Estimated Memory Required (Weights + KV Cache) |
| --- | --- | --- |
| `qwen3.8:27b` (default 4-bit / `Q4_K_M`) | ~18 GB | ~16-19 GB for weights alone; 24 GB VRAM recommended |
| `qwen3.8:27b-q8_0` (8-bit) | ~30-31 GB | ~32-36+ GB VRAM/RAM |
| `qwen3.8:27b-bf16` (16-bit) | ~56 GB | ~60+ GB VRAM/RAM |

### Hardware Notes

- **Consumer Laptops (4-8 GB VRAM, 16 GB RAM)**: A 27B parameter model will not fit in laptop VRAM and will typically fail with out-of-memory errors on 16 GB RAM systems. On 32 GB+ RAM systems, CPU offloading is possible but noticeably slow; consider increasing `OLLAMA_TIMEOUT` in `.env` or configuring a smaller model tag.
- **Windows WSL 2 Memory Limits**: If running CPU inference via Docker Desktop on Windows, verify that `%UserProfile%\.wslconfig` allocates sufficient memory to WSL 2.
- **Dedicated GPU Servers**: On Linux hosts with a 24 GB+ VRAM NVIDIA GPU (such as RTX 3090, RTX 4090, L4, A10G, or A100) and the NVIDIA Container Toolkit installed, uncomment the `deploy:` block in `docker-compose.yml` to expose the GPU to the `ollama` container:

```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: all
          capabilities: [gpu]
```

---

## Operations and Troubleshooting

### Restart Without Re-Downloading Models

Because model weights live in the `ollama_data` volume, stopping and restarting containers does not trigger a new download:

```bash
docker compose down
docker compose up -d ollama
docker compose run --rm python-client
```

### Inspect Container Logs

If `ollama` fails its healthcheck or returns an HTTP 500 memory error:

```bash
docker compose logs ollama
```

### Full Cleanup (Removes Downloaded Models)

To remove all containers, networks, and the persistent `ollama_data` volume:

```bash
docker compose down -v
```

> **Warning:** Adding `-v` permanently deletes all downloaded model weights stored in `ollama_data`.

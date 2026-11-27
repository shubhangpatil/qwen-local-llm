# qwen-local-llm

A minimal, self-hosted local LLM demo using **Ollama** and **Python** inside **Docker Compose**.

The setup runs two containers on a shared Docker Compose network:

1. **`ollama`** (`ollama/ollama:latest`) — Serves the local LLM API on port `11434` and persists downloaded model weights in a named Docker volume (`ollama_data`).
2. **`python-client`** (`python:3.12-slim`) — Interactive terminal client built with Python's standard library only (`urllib.request`, `json`, `os`). It communicates with Ollama at `http://ollama:11434/api/chat` using the Docker Compose service name.

No cloud API keys, LangChain, LlamaIndex, or web frameworks are used.

---

## Project Structure

```text
qwen-local-llm/
├── app.py               # Interactive Python terminal client using stdlib HTTP/JSON
├── Dockerfile           # Lightweight Python 3.12 container definition
├── docker-compose.yml   # Defines ollama and python-client services + persistent volume
├── .env.example         # Template for OLLAMA_MODEL, OLLAMA_URL, and OLLAMA_TIMEOUT
├── .gitignore           # Excludes .env and Python cache files
└── README.md            # Setup, PowerShell commands, and hardware notes
```

---

## Model Configuration

- **Verified Ollama library model:** [`qwen3.8`](https://ollama.com/library/qwen3.8)
- **Exact tag configured in `.env.example`:** `qwen3.8:27b` (default 4-bit quantization, ~18 GB download)
- **Other available 27B tags:** `qwen3.8:27b-q4_K_M`, `qwen3.8:27b-q8_0` (~30 GB), `qwen3.8:27b-bf16` (~56 GB)

The model name is **not** hardcoded across source files; it is configured via the `OLLAMA_MODEL` environment variable in `.env` (copied from `.env.example`).

### How to change the model

1. Edit `.env` and update `OLLAMA_MODEL`:
   ```env
   OLLAMA_MODEL=qwen3.8:27b-q4_K_M
   ```
2. Pull the new tag into the persistent Ollama volume:
   ```powershell
   docker compose exec ollama ollama pull qwen3.8:27b-q4_K_M
   ```
3. Run `docker compose run --rm python-client`.

---

## Windows PowerShell Commands (Docker Desktop)

Open PowerShell inside the `qwen-local-llm` directory:

```powershell
cd qwen-local-llm
```

### 1. Create your `.env` file (one-time)

```powershell
Copy-Item .env.example .env
```

### 2. Build the Python client image

```powershell
docker compose build python-client
```

### 3. Start the Ollama container

```powershell
docker compose up -d ollama
```

Check that the `ollama` container is `healthy` before pulling or chatting:

```powershell
docker compose ps
```

### 4. Pull the Qwen 27B model (one-time download)

This downloads `qwen3.8:27b` (~18 GB) into the persistent `ollama_data` Docker volume so it is **not** re-downloaded on future restarts:

```powershell
docker compose exec ollama ollama pull qwen3.8:27b
```

Verify the model is stored locally:

```powershell
docker compose exec ollama ollama list
```

### 5. Run the Python client interactively

```powershell
docker compose run --rm python-client
```

Type a prompt at `You:` and press Enter. Type `exit` to quit.

### 6. Stop the containers (keeps downloaded model weights)

```powershell
docker compose down
```

### 7. Restart without downloading the model again

```powershell
docker compose up -d ollama
docker compose run --rm python-client
```

### 8. Remove containers and delete the model volume (only when you want a full cleanup)

> **Warning:** This permanently deletes the downloaded model weights (`ollama_data`), requiring another ~18 GB download next time.

```powershell
docker compose down -v
```

---

## Hardware Considerations (ASUS TUF Gaming F15 / Windows 11)

Do not assume a laptop has sufficient GPU VRAM or system RAM for a **27B** dense model:

| Tag / Quantization | Approximate Download Size | Estimated Memory Needed (Weights + Runtime/KV Cache) |
| --- | --- | --- |
| `qwen3.8:27b` (default 4-bit / `Q4_K_M`) | ~18 GB | **~16–19 GB** for weights alone; **24 GB VRAM** recommended for smooth GPU inference with context |
| `qwen3.8:27b-q8_0` (8-bit) | ~30–31 GB | **~32–36+ GB** VRAM/RAM |
| `qwen3.8:27b-bf16` (16-bit) | ~56 GB | **~60+ GB** VRAM/RAM |

### What this means on an ASUS TUF Gaming F15

- Most ASUS TUF Gaming F15 configurations ship with laptop GPUs having **4 GB, 6 GB, or 8 GB VRAM** and **16 GB or 32 GB** of system RAM.
- Because `qwen3.8:27b` requires ~18 GB just for the 4-bit model weights, it **will not fit inside typical laptop VRAM**.
- On a **16 GB RAM** laptop, loading `qwen3.8:27b` will typically fail due to out-of-memory errors.
- On a **32 GB+ RAM** laptop, Ollama may partially or fully offload the model to system RAM/CPU, which will run **very slowly** (often seconds per token).
- Also ensure Docker Desktop on Windows (WSL2 backend) has enough memory allocated in `%UserProfile%\.wslconfig` if testing on CPU/RAM.

### Running on a Suitable GPU Server with the Same Docker Configuration

To demonstrate or run `qwen3.8:27b` at fast interactive speeds using this exact project:

1. Provision a Linux server or cloud VM with a **24 GB+ VRAM NVIDIA GPU** (e.g., RTX 3090, RTX 4090, L4, A10G, or A100) and at least 32 GB system RAM.
2. Install Docker Engine, Docker Compose, and the **NVIDIA Container Toolkit** (`nvidia-ctk`).
3. Copy the `qwen-local-llm` folder to the server and create `.env` (`cp .env.example .env`).
4. In `docker-compose.yml`, uncomment the `deploy:` NVIDIA GPU reservation block under the `ollama` service.
5. Run the exact same workflow:
   ```bash
   docker compose build python-client
   docker compose up -d ollama
   docker compose exec ollama ollama pull qwen3.8:27b
   docker compose run --rm python-client
   ```

"""Minimal interactive terminal client for a locally hosted Ollama LLM."""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def get_config() -> tuple[str, str, int]:
    """Read required configuration from environment variables."""
    ollama_url = os.environ.get("OLLAMA_URL", "http://ollama:11434/api/chat").strip()
    model_name = os.environ.get("OLLAMA_MODEL", "").strip()
    timeout_raw = os.environ.get("OLLAMA_TIMEOUT", "300").strip()

    if not ollama_url:
        print("Error: OLLAMA_URL environment variable is empty.", file=sys.stderr)
        sys.exit(1)

    if not model_name:
        print(
            "Error: OLLAMA_MODEL environment variable is not set.\n"
            "Copy .env.example to .env and set OLLAMA_MODEL before starting.",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        timeout_seconds = int(timeout_raw)
        if timeout_seconds <= 0:
            raise ValueError
    except ValueError:
        print(
            f"Error: OLLAMA_TIMEOUT must be a positive integer, got {timeout_raw!r}.",
            file=sys.stderr,
        )
        sys.exit(1)

    return ollama_url, model_name, timeout_seconds


def build_tags_url(chat_url: str) -> str:
    """Derive Ollama's /api/tags endpoint URL from the configured /api/chat URL."""
    parsed = urllib.parse.urlsplit(chat_url)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/api/tags", "", ""))


def wait_for_ollama(tags_url: str, max_attempts: int = 15, delay_seconds: float = 2.0) -> list[str]:
    """Wait until the Ollama server responds and return the list of downloaded model names."""
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        try:
            with urllib.request.urlopen(tags_url, timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
                models = payload.get("models", [])
                return [m.get("name", "") for m in models if isinstance(m, dict)]
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            if attempt == 1:
                print("Waiting for Ollama server to become ready...")
            if attempt < max_attempts:
                time.sleep(delay_seconds)

    print(
        f"\nError: Could not connect to Ollama at {tags_url}.\n"
        f"Details: {last_error}\n"
        "Make sure the 'ollama' service is running: docker compose up -d ollama",
        file=sys.stderr,
    )
    sys.exit(1)


def is_model_available(model_name: str, installed_models: list[str]) -> bool:
    """Check whether the requested model tag is present in Ollama's local registry."""
    candidates = {model_name}
    if ":" not in model_name:
        candidates.add(f"{model_name}:latest")
    return any(installed in candidates for installed in installed_models)


def extract_error_message(error_body: str) -> str:
    """Extract a readable error string from an Ollama JSON error payload."""
    try:
        data = json.loads(error_body)
        if isinstance(data, dict) and "error" in data:
            return str(data["error"])
    except json.JSONDecodeError:
        pass
    return error_body.strip() or "Unknown HTTP error"


def send_chat_request(
    chat_url: str,
    model_name: str,
    messages: list[dict[str, str]],
    timeout_seconds: int,
) -> str:
    """Send a non-streaming chat request to Ollama and return the assistant reply."""
    payload = json.dumps(
        {
            "model": model_name,
            "messages": messages,
            "stream": False,
        }
    ).encode("utf-8")

    request = urllib.request.Request(
        chat_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        data = json.loads(response.read().decode("utf-8"))

    message = data.get("message")
    if not isinstance(message, dict):
        raise ValueError("Unexpected response format from Ollama (missing 'message').")

    content = (message.get("content") or "").strip()
    if not content and message.get("thinking"):
        # Some reasoning models populate 'thinking' even if final 'content' is empty.
        return str(message["thinking"]).strip()
    return content


def main() -> None:
    """Run the interactive terminal chat loop."""
    chat_url, model_name, timeout_seconds = get_config()
    tags_url = build_tags_url(chat_url)

    installed_models = wait_for_ollama(tags_url)
    if not is_model_available(model_name, installed_models):
        print(
            f"\nError: Model '{model_name}' has not been downloaded into Ollama yet.\n"
            "Pull it first with:\n"
            f"  docker compose exec ollama ollama pull {model_name}\n",
            file=sys.stderr,
        )
        sys.exit(1)

    print("============================================================")
    print("  Local Qwen LLM Client (Ollama + Docker)")
    print(f"  Model : {model_name}")
    print(f"  Server: {chat_url}")
    print("  Type your prompt below, or type 'exit' to quit.")
    print("============================================================\n")

    messages: list[dict[str, str]] = []

    while True:
        try:
            prompt = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if not prompt:
            continue

        if prompt.lower() == "exit":
            print("Goodbye.")
            break

        messages.append({"role": "user", "content": prompt})

        try:
            print("Thinking...")
            reply = send_chat_request(chat_url, model_name, messages, timeout_seconds)
            if not reply:
                print("Assistant: [No text returned by the model]\n")
            else:
                print(f"Assistant: {reply}\n")
                messages.append({"role": "assistant", "content": reply})
        except urllib.error.HTTPError as exc:
            messages.pop()
            raw_body = exc.read().decode("utf-8", errors="replace")
            detail = extract_error_message(raw_body)
            if exc.code == 404 or "not found" in detail.lower():
                print(
                    f"\nError: Model '{model_name}' is not available in Ollama ({detail}).\n"
                    f"Download it with: docker compose exec ollama ollama pull {model_name}\n",
                    file=sys.stderr,
                )
            else:
                print(
                    f"\nError: Ollama returned HTTP {exc.code}: {detail}\n"
                    "If this is a memory/loading failure, check 'docker compose logs ollama'.\n",
                    file=sys.stderr,
                )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            messages.pop()
            print(
                f"\nConnection error while contacting Ollama: {exc}\n"
                "Verify the Ollama container is running and healthy ('docker compose ps').\n",
                file=sys.stderr,
            )
        except (json.JSONDecodeError, ValueError) as exc:
            messages.pop()
            print(f"\nError parsing Ollama response: {exc}\n", file=sys.stderr)


if __name__ == "__main__":
    main()

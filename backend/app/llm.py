"""Client for any OpenAI-compatible server: Ollama, vLLM, llama.cpp."""
import json
import time
from collections.abc import Iterator

import httpx

from app.config import settings


class LLMUnavailable(Exception):
    pass


def stream(messages: list[dict]) -> Iterator[str]:
    """Yields the answer piece by piece."""
    deadline = time.monotonic() + settings.llm_timeout
    payload = {"model": settings.llm_model, "messages": messages, "stream": True, "temperature": 0.1}
    try:
        with httpx.stream("POST", f"{settings.llm_url}/chat/completions", json=payload,
                          timeout=httpx.Timeout(settings.llm_timeout, connect=3)) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if time.monotonic() > deadline:
                    raise LLMUnavailable("answer took too long")
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                choices = json.loads(line[6:]).get("choices") or [{}]
                if piece := choices[0].get("delta", {}).get("content"):
                    yield piece
    except (httpx.HTTPError, json.JSONDecodeError) as error:
        raise LLMUnavailable(str(error)) from error
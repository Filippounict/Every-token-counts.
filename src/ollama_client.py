from dataclasses import dataclass
import re
import time
from typing import List, Tuple

import requests

from src.config import MODEL_NAME, OLLAMA_BASE_URL, REQUEST_TIMEOUT_SEC, SEED, TEMPERATURE

_THINK_SPLIT_RE = re.compile(r"<think>(.*?)</think>", flags=re.DOTALL | re.IGNORECASE)


@dataclass
class InferenceResult:
    response_text: str
    thinking_text: str
    prompt_tokens: int
    generated_tokens: int
    done_reason: str
    runtime_sec: float
    prompt_eval_sec: float
    eval_sec: float
    ollama_total_sec: float


def _split_inline_thinking(content: str, thinking: str) -> Tuple[str, str]:
    if thinking:
        return content.strip(), thinking.strip()
    if "<think>" not in content.lower():
        return content.strip(), ""

    found = _THINK_SPLIT_RE.findall(content)
    visible = _THINK_SPLIT_RE.sub("", content)
    if "<think>" in visible.lower():
        idx = visible.lower().find("<think>")
        found.append(visible[idx + len("<think>") :])
        visible = visible[:idx]
    return visible.strip(), "\n".join(x.strip() for x in found).strip()


def list_local_models(base_url: str = OLLAMA_BASE_URL) -> List[str]:
    resp = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=10)
    resp.raise_for_status()
    data = resp.json()
    return [m.get("name", "") for m in data.get("models", [])]


def check_ollama_ready(
    model: str = MODEL_NAME, base_url: str = OLLAMA_BASE_URL
) -> None:
    try:
        models = list_local_models(base_url=base_url)
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Cannot connect to Ollama at {base_url}. Start Ollama first."
        ) from exc

    if model not in models and f"{model}:latest" not in models:
        raise RuntimeError(
            f"Model '{model}' not found in Ollama (available: {models})."
        )


def query_ollama(
    prompt: str,
    num_predict: int = 256,
    think: bool = False,
    model: str = MODEL_NAME,
    temperature: float = TEMPERATURE,
    seed: int = SEED,
    base_url: str = OLLAMA_BASE_URL,
    timeout_sec: int = REQUEST_TIMEOUT_SEC,
) -> InferenceResult:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "think": bool(think),
        "options": {
            "temperature": float(temperature),
            "seed": int(seed),
            "num_predict": int(num_predict),
        },
    }

    t0 = time.perf_counter()
    resp = requests.post(
        f"{base_url.rstrip('/')}/api/chat",
        json=payload,
        timeout=timeout_sec,
    )
    runtime_sec = time.perf_counter() - t0
    resp.raise_for_status()
    data = resp.json()

    message = data.get("message", {}) or {}
    raw_content = message.get("content", "") or ""
    raw_thinking = message.get("thinking", "") or ""
    visible_text, thinking_text = _split_inline_thinking(raw_content, raw_thinking)

    ns_to_sec = 1e-9
    return InferenceResult(
        response_text=visible_text,
        thinking_text=thinking_text,
        prompt_tokens=int(data.get("prompt_eval_count", 0) or 0),
        generated_tokens=int(data.get("eval_count", 0) or 0),
        done_reason=str(data.get("done_reason", "") or ""),
        runtime_sec=runtime_sec,
        prompt_eval_sec=float(data.get("prompt_eval_duration", 0) or 0) * ns_to_sec,
        eval_sec=float(data.get("eval_duration", 0) or 0) * ns_to_sec,
        ollama_total_sec=float(data.get("total_duration", 0) or 0) * ns_to_sec,
    )


def warmup_model(
    model: str = MODEL_NAME, base_url: str = OLLAMA_BASE_URL
) -> InferenceResult:
    return query_ollama(
        prompt="Reply with the single word: ready.",
        num_predict=8,
        think=False,
        model=model,
        base_url=base_url,
    )

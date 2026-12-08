"""The only file that talks to the LLM provider. Swap providers here.

Uses an OpenAI-compatible API: Ollama cloud, a local Ollama, or Docker Model Runner
(set OLLAMA_BASE_URL / OLLAMA_API_KEY / LLM_MODEL in .env).
"""
import logging
import os
import re

log = logging.getLogger("nids.llm")
BASE_URL = os.getenv("OLLAMA_BASE_URL", "https://ollama.com/v1")
MODEL = os.getenv("LLM_MODEL", "deepseek-v4.1-flash")
TIMEOUT_S = 25.0  # the dashboard gives the assistant 30 s in total
# Reasoning models spend tokens "thinking" before they answer, so leave plenty of room.
MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "2000"))
# Asks reasoning models (LFM3, Qwen3, ...) to skip the thinking step. Set to 0 if your server rejects it.
DISABLE_THINKING = os.getenv("LLM_DISABLE_THINKING", "1") == "1"

# Removes <think>...</think>, and also an unfinished <think>... that never closed.
THINK_RE = re.compile(r"<think>.*?(</think>|$)", re.DOTALL)


def configured() -> bool:
    return bool(os.getenv("OLLAMA_API_KEY"))


def generate(system: str, user: str) -> str:
    from openai import OpenAI

    client = OpenAI(
        base_url=BASE_URL,
        api_key=os.environ["OLLAMA_API_KEY"],
        timeout=TIMEOUT_S,
        max_retries=0,   # the dashboard doesn't retry, and neither should we
    )
    kwargs = {}
    if DISABLE_THINKING:
        kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}

    completion = client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        **kwargs,
    )
    choice = completion.choices[0]
    raw = choice.message.content or ""
    text = THINK_RE.sub("", raw).strip()
    if not text:
        # Shows up in `docker compose logs backend`; finish_reason=length means it ran out of tokens.
        log.error("LLM returned no answer text (finish_reason=%s, raw_length=%d, completion_tokens=%s)",
                  choice.finish_reason, len(raw), getattr(completion.usage, "completion_tokens", "?"))
    return text
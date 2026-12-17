"""
WhatsappAi.py - asks the LLM for a reply.

Settings come from Backend/.env through Common_configs (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, ...), so the model can be
changed without editing code. Before, this file hard-coded the URL and model (the .env values were ignored) and printed
the first characters of the API key to the console - the key is never logged now.
"""
import re

from openai import AsyncOpenAI

from FastAPI_WebAuth.Common_configs import (
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS,
)

MAX_REPLY_CHARS = 3500

# Section titles that only exist inside OUR system prompt. If one shows up in a reply, the model is leaking its instructions.
_PROMPT_MARKERS = (
    "# Rules (always follow",
    "# Contact Relationship & Dynamic Tone",
    "# Response style and Tone",
    "# Your main task",
    "Detected Relationship:",
    "# Learned style",
    "# Extra rules from the account owner",
)

_client: AsyncOpenAI | None = None


class LLMNotConfigured(RuntimeError):
    """No LLM_API_KEY: the worker cannot answer. Raised so the problem is visible instead of silently sending nothing."""


def llm_ready() -> bool:
    return bool(LLM_API_KEY)


def _get_client() -> AsyncOpenAI:
    global _client
    if not LLM_API_KEY:
        raise LLMNotConfigured("LLM_API_KEY is empty. Put your key in Backend/.env (free keys: https://openrouter.ai/keys).")
    if _client is None:
        _client = AsyncOpenAI(
            base_url=LLM_BASE_URL,
            api_key=LLM_API_KEY,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=2,
            default_headers={"X-Title": "Web Vector"},
        )
        print(f"[LLM] ready | model={LLM_MODEL} | endpoint={LLM_BASE_URL} | key={'set' if LLM_API_KEY else 'missing'}")
    return _client


def leaks_prompt(text: str) -> bool:
    """True when the reply repeats headings of our own system prompt."""
    return any(marker in (text or "") for marker in _PROMPT_MARKERS)


def clean_reply(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"</?think>", "", text, flags=re.IGNORECASE).strip()
    return text[:MAX_REPLY_CHARS]


async def generate_reply(messages: list[dict]) -> str:
    client = _get_client()
    print(f"[LLM] request | model={LLM_MODEL} | messages={len(messages)}")

    try:
        response = await client.chat.completions.create(
            model=LLM_MODEL,
            messages=messages,
            max_tokens=LLM_MAX_TOKENS,
            temperature=LLM_TEMPERATURE,
        )
    except Exception as error:
        print(f"[LLM] error | {type(error).__name__}: {str(error)[:300]}")
        raise

    if not response.choices:
        return ""

    reply = clean_reply(response.choices[0].message.content or "")
    if leaks_prompt(reply):
        print("[LLM] dropped a reply that repeated the system prompt")
        return ""

    print(f"[LLM] reply | characters={len(reply)}")
    return reply

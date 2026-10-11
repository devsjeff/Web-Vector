from FastAPI_WebAuth.Common_configs import LLM_API_KEY
import re
from openai import AsyncOpenAI

LLM_BASE_URL = "https://openrouter.ai/api/v1"
LLM_API_KEY = LLM_API_KEY
LLM_MODEL = "openrouter/free"
LLM_MAX_TOKENS = 1000
LLM_TIMEOUT_SECONDS = 60

MAX_REPLY_CHARS = 3500

_client = None


def _get_client():
    global _client

    if _client is None:
        print("FILE:", __file__)
        print("LLM_BASE_URL:", LLM_BASE_URL)
        print("LLM_MODEL:", LLM_MODEL)
        print("API KEY LOADED:", bool(LLM_API_KEY))
        print("API KEY PREFIX:", LLM_API_KEY[:15] + "..." if LLM_API_KEY else "EMPTY")

        _client = AsyncOpenAI(
            base_url=LLM_BASE_URL,
            api_key=LLM_API_KEY,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=2,
            default_headers={
                "X-Title": "Web Vector",
            },
        )

    return _client


def clean_reply(text: str) -> str:
    text = re.sub(
        r"<think>.*?</think>",
        "",
        text or "",
        flags=re.DOTALL | re.IGNORECASE,
    )

    text = re.sub(
        r"</?think>",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()

    return text[:MAX_REPLY_CHARS]


async def generate_reply(messages: list[dict]) -> str:
    client = _get_client()

    print(
        f"[LLM] sending request | "
        f"model={LLM_MODEL} | "
        f"messages={len(messages)}"
    )

    try:
        response = await client.chat.completions.create(
            model=LLM_MODEL,
            messages=messages,
            max_tokens=LLM_MAX_TOKENS,
            temperature=0.7,
        )

    except Exception as e:
        print("========== LLM ERROR ==========")
        print("Error type:", type(e).__name__)
        print("Error:", str(e))
        print("================================")
        raise

    if not response.choices:
        return ""

    content = response.choices[0].message.content or ""

    print(
        f"[LLM] response received | "
        f"characters={len(content)}"
    )

    return clean_reply(content)
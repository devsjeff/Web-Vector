"""
embeddings.py - 768-dimensional vectors for the pgvector memory, plus the text tokenizer the memory ranking shares.

Two engines, and every vector is tagged with the engine that made it (see `generate_embedding_ex`):

  remote:<model>   a real neural embedding model (OpenAI, Ollama, ...). Understands meaning.
  local-hash-v2    built-in, offline, deterministic. Hashes normalised words, word pairs and character n-grams.
                   It is lexical, not neural: "mummy" matches "mom" (we map them) but "automobile" will not match "car".
                   It never fails, costs nothing and keeps all text on this machine.

Vectors from different engines live in different spaces and must NEVER be compared with each other, so the memory
search only compares vectors with the same tag (everything else is still reachable through keyword + recency ranking).

If the remote engine fails twice in a row it is skipped for 5 minutes (circuit breaker). Before, every single message
waited for the full network timeout, twice, when a provider had no embeddings endpoint.
"""
import hashlib
import math
import re
import time
import unicodedata
from collections import defaultdict
from typing import Sequence

from openai import AsyncOpenAI

from FastAPI_WebAuth.Common_configs import (
    EMBEDDING_API_KEY,
    EMBEDDING_BASE_URL,
    EMBEDDING_MODEL,
    EMBEDDING_PROVIDER,
    EMBEDDING_TIMEOUT_SECONDS,
)

EMBEDDING_DIM = 768
LOCAL_SOURCE = "local-hash-v2"
BREAKER_SECONDS = 300

# ---------------------------------------------------------------- tokenizer (shared with memory ranking)

_TOKEN_RE = re.compile(r"[A-Za-z0-9À-ɏ]+(?:['’][A-Za-z]+)?|[ऀ-ॣ०-ൿ]+|\w+")

# Common SMS / Hinglish spellings -> one canonical form, and English <-> Hinglish family words that mean the same.
_SPELLING = {
    "nahin": "nahi", "nhi": "nahi", "nai": "nahi", "nahee": "nahi",
    "acha": "accha", "achha": "accha", "acchha": "accha", "achchha": "accha",
    "thik": "theek", "tik": "theek", "theak": "theek",
    "kl": "kal", "psnd": "pasand", "pasnd": "pasand", "psand": "pasand",
    "khaana": "khana", "bohot": "bahut", "bohat": "bahut", "boht": "bahut", "bhot": "bahut",
    "mujhko": "mujhe", "muje": "mujhe", "mjhe": "mujhe",
    "kyu": "kyun", "kyon": "kyun",
    "pls": "please", "plz": "please", "plss": "please",
    "tmrw": "tomorrow", "tmr": "tomorrow", "2moro": "tomorrow", "tomorow": "tomorrow",
    "u": "you", "ur": "your", "r": "are", "bcoz": "because", "coz": "because", "cuz": "because",
    "msg": "message", "txt": "text", "bday": "birthday", "b'day": "birthday", "janamdin": "birthday", "janmdin": "birthday",
    "mom": "mummy", "mum": "mummy", "maa": "mummy", "mother": "mummy", "mommy": "mummy", "mummyji": "mummy",
    "dad": "papa", "pappa": "papa", "father": "papa", "daddy": "papa", "pitaji": "papa",
    "veg": "vegetarian", "veggie": "vegetarian", "shakahari": "vegetarian",
    "pyaaz": "onion", "pyaz": "onion", "aloo": "potato", "dahi": "curd", "paani": "water", "pani": "water",
    "khush": "happy", "udaas": "sad", "gussa": "angry", "paisa": "money", "paise": "money", "rupaye": "money",
    "ghar": "home", "shaadi": "wedding", "naukri": "job", "kaam": "work", "dost": "friend", "yaar": "friend",
    "behen": "sister", "bahen": "sister", "bhai": "brother", "bhaiya": "brother", "beti": "daughter", "beta": "son",
}

_STOPWORDS = frozenset(
    """
    a an the is am are was were be been being to of in on at for and or but it its this that these those
    i you he she we they my your his her our their me him them us do does did will would can could should shall may might
    have has had with as so if then than there here not no never just very really also too
    hai hain ho hoon hun hu tha thi the ka ki ke ko se mein me mai main par pe ne aur ya toh to bhi hi kya yeh ye woh wo
    is us un tum aap tu hum mera meri mere tera teri tere apna apni apne kar karo kiya ek nahi na jo ab phir
    """.split()
)

_HINDI_ENDINGS = ("ta", "ti", "te")
_ENGLISH_ENDINGS = ("ing", "ed", "ly", "es", "s")


def _stem(token: str) -> str:
    """A very light stemmer (likes/liked/liking -> lik, rehta/rehti -> reh). Good enough to line words up."""
    if not token.isascii() or len(token) <= 3:
        return token
    for suffix in _ENGLISH_ENDINGS:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[: -len(suffix)]
            break
    else:
        if len(token) >= 5 and token.endswith(_HINDI_ENDINGS):
            token = token[:-2]
    if len(token) >= 4 and token.endswith("e"):
        token = token[:-1]
    return token


def tokenize(text: str, drop_stopwords: bool = True) -> list[str]:
    """Lower-cased, spelling-normalised, lightly stemmed words. Stopwords are dropped unless that would leave nothing."""
    normalized = unicodedata.normalize("NFKC", (text or "")).lower()
    raw = [m.group(0) for m in _TOKEN_RE.finditer(normalized)]
    mapped = [_SPELLING.get(tok, tok) for tok in raw]
    kept = [t for t in mapped if len(t) > 1 or not t.isascii()]
    if drop_stopwords:
        content = [t for t in kept if t not in _STOPWORDS]
        if content:
            kept = content
    return [_stem(t) for t in kept]


# ---------------------------------------------------------------- offline engine


def _bucket(feature: str, dim: int) -> tuple[int, float]:
    digest = int.from_bytes(hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest(), "big")
    return digest % dim, (1.0 if (digest >> 63) & 1 else -1.0)


def fallback_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """
    The offline engine (local-hash-v2): signed feature hashing of words, word pairs and character trigrams,
    L2-normalised so cosine similarity works. Deterministic, no network, never raises.
    """
    vec = [0.0] * dim
    tokens = tokenize(text)
    if not tokens:
        vec[0] = 1.0
        return vec if (text or "").strip() else [0.0] * dim

    features: dict[str, float] = defaultdict(float)
    for i, tok in enumerate(tokens):
        features["w:" + tok] += 1.0
        if i + 1 < len(tokens):
            features["b:" + tok + " " + tokens[i + 1]] += 0.5
        padded = f"^{tok}$"
        if len(tok) >= 3:
            for j in range(len(padded) - 2):
                features["c:" + padded[j : j + 3]] += 0.2

    for feature, weight in features.items():
        idx, sign = _bucket(feature, dim)
        vec[idx] += sign * weight

    norm = math.sqrt(sum(x * x for x in vec))
    if norm < 1e-9:
        vec[0] = 1.0
        return vec
    return [round(x / norm, 6) for x in vec]


# ---------------------------------------------------------------- remote engine

_client: AsyncOpenAI | None = None
_breaker = {"fails": 0, "open_until": 0.0}
_send_dimensions = {"value": True}


def _get_openai_client() -> AsyncOpenAI | None:
    global _client
    if _client is None and EMBEDDING_API_KEY:
        try:
            _client = AsyncOpenAI(
                base_url=EMBEDDING_BASE_URL,
                api_key=EMBEDDING_API_KEY,
                timeout=EMBEDDING_TIMEOUT_SECONDS,
                max_retries=0,
            )
        except Exception:
            _client = None
    return _client


def remote_enabled() -> bool:
    return EMBEDDING_PROVIDER != "local" and bool(EMBEDDING_API_KEY)


def _remote_allowed(now: float | None = None) -> bool:
    return remote_enabled() and (now if now is not None else time.time()) >= _breaker["open_until"]


def _record_remote_result(ok: bool, now: float | None = None) -> None:
    if ok:
        _breaker["fails"] = 0
        return
    _breaker["fails"] += 1
    if _breaker["fails"] >= 2:
        _breaker["open_until"] = (now if now is not None else time.time()) + BREAKER_SECONDS
        _breaker["fails"] = 0


def remote_source() -> str:
    return f"remote:{EMBEDDING_MODEL}"


def current_engine() -> dict:
    """What the dashboard shows: which engine new memories are written with right now."""
    if _remote_allowed():
        return {"source": remote_source(), "neural": True}
    return {"source": LOCAL_SOURCE, "neural": False}


async def _remote_embedding(text: str) -> list[float] | None:
    client = _get_openai_client()
    if client is None:
        return None
    for _ in range(2):  # the second round only happens when the server rejected the `dimensions` argument
        try:
            kwargs = {"input": text, "model": EMBEDDING_MODEL}
            if _send_dimensions["value"]:
                kwargs["dimensions"] = EMBEDDING_DIM
            resp = await client.embeddings.create(**kwargs)
            raw = list(resp.data[0].embedding) if resp.data else []
        except Exception as error:  # noqa: BLE001 - any provider error means "use the offline engine"
            if _send_dimensions["value"] and "dimension" in str(error).lower():
                _send_dimensions["value"] = False
                continue
            _record_remote_result(False)
            return None

        if len(raw) < EMBEDDING_DIM:
            _record_remote_result(False)
            return None
        vec = raw[:EMBEDDING_DIM]
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        _record_remote_result(True)
        return [float(x / norm) for x in vec]
    _record_remote_result(False)
    return None


async def generate_embedding_ex(text: str) -> tuple[list[float], str]:
    """(vector, engine tag). Remote first when allowed, otherwise the offline engine. Never raises."""
    cleaned = (text or "").strip()
    if not cleaned:
        return [0.0] * EMBEDDING_DIM, LOCAL_SOURCE

    if _remote_allowed():
        vec = await _remote_embedding(cleaned)
        if vec is not None:
            return vec, remote_source()

    return fallback_embedding(cleaned, dim=EMBEDDING_DIM), LOCAL_SOURCE


async def generate_embedding(text: str) -> list[float]:
    """Vector only (kept for older callers). Prefer `generate_embedding_ex`, which also says which engine made it."""
    vec, _source = await generate_embedding_ex(text)
    return vec


def cosine_similarity(v1: Sequence[float], v2: Sequence[float]) -> float:
    """Computes cosine similarity between two float vectors."""
    if len(v1) != len(v2) or not v1:
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 < 1e-9 or norm2 < 1e-9:
        return 0.0
    return dot / (norm1 * norm2)

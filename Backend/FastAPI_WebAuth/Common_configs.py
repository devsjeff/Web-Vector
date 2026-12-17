import os
from dotenv import load_dotenv

# Loads Backend/.env (python-dotenv walks up from this file's folder until it finds one).
load_dotenv()


def _first(*names: str, default: str = "") -> str:
    """First non-empty environment variable out of `names` (lets old .env files keep working)."""
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip() != "":
            return value.strip()
    return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# True in development (insecure cookies ok on localhost).
# Set DEV_MODE=false in production so Secure cookies are used.
dev = _bool("DEV_MODE", True)

# ---------------------------------------------------------------- Postgres / Redis
# Defaults match docker-compose.yml so `docker compose up -d` works with no .env at all.
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://webvector:webvector@localhost:5432/webvector")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# ---------------------------------------------------------------- Web (dashboard origins allowed to call this API)
CORS_ORIGINS = [
    o.strip()
    for o in _first("FASTAPI_CORS_ORIGINS", "FASTIFY_CORS_HOST_ORIGIN", default="http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]

# ---------------------------------------------------------------- Mail
GMAIL_EMAIL = os.getenv("EMAIL_ADDRESS", "your-email@gmail.com")
GMAIL_APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD", "your-app-password")

# ---------------------------------------------------------------- JWT (Node verifies with the SAME secret)
_DEV_SECRET = "dev-only-secret-change-me-before-production-0123456789"
JWT_SECRET = os.getenv("JWT_SECRET", _DEV_SECRET)
if JWT_SECRET == _DEV_SECRET and not dev:
    raise RuntimeError("JWT_SECRET must be set when DEV_MODE=false")

# ---------------------------------------------------------------- Kafka (Node <-> Python bridge)
KAFKA_BROKERS = os.getenv("KAFKA_BROKERS", "localhost:9092")
KAFKA_TOPIC_INCOMING = os.getenv("KAFKA_TOPIC_INCOMING", "whatsapp.incoming")  # Node  -> Python
KAFKA_TOPIC_OUTGOING = os.getenv("KAFKA_TOPIC_OUTGOING", "whatsapp.outgoing")  # Python -> Node
# KAFKA_PY_GROUP_ID is the name older .env files used.
KAFKA_WORKER_GROUP_ID = _first("KAFKA_WORKER_GROUP_ID", "KAFKA_PY_GROUP_ID", default="web-vector-python-worker")
# Events older than this are dropped (protects against replaying an old backlog to real people).
EVENT_MAX_AGE_SECONDS = _int("EVENT_MAX_AGE_SECONDS", 900)

# ---------------------------------------------------------------- LLM (any OpenAI-compatible API)
# OPENAI_BASE_URL / OPENAI_MODEL / OPENROUTER_API_KEY / OPENAI_API_KEY are accepted as older names.
LLM_BASE_URL = _first("LLM_BASE_URL", "OPENAI_BASE_URL", default="https://openrouter.ai/api/v1")
LLM_API_KEY = _first("LLM_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY")
LLM_MODEL = _first("LLM_MODEL", "OPENAI_MODEL", default="openrouter/free")
LLM_MAX_TOKENS = _int("LLM_MAX_TOKENS", 500)
LLM_TIMEOUT_SECONDS = _int("LLM_TIMEOUT_SECONDS", 60)
LLM_TEMPERATURE = _float("LLM_TEMPERATURE", 0.7)

# ---------------------------------------------------------------- Embeddings (semantic memory)
# EMBEDDING_PROVIDER=auto  -> try the embeddings API, fall back to the built-in offline engine if it is unavailable
# EMBEDDING_PROVIDER=local -> always use the offline engine (no network, no cost, nothing leaves this machine)
# Many chat-only providers (including OpenRouter's free tier) have no embeddings endpoint; "local" is then the
# honest choice. For real neural embeddings point EMBEDDING_BASE_URL at OpenAI or a local Ollama
# (http://localhost:11434/v1 with EMBEDDING_MODEL=nomic-embed-text, which is natively 768-dimensional).
EMBEDDING_PROVIDER = _first("EMBEDDING_PROVIDER", default="auto").lower()
EMBEDDING_BASE_URL = _first("EMBEDDING_BASE_URL", default=LLM_BASE_URL)
EMBEDDING_API_KEY = _first("EMBEDDING_API_KEY", default=LLM_API_KEY)
EMBEDDING_MODEL = _first("EMBEDDING_MODEL", default="text-embedding-3-small")
EMBEDDING_TIMEOUT_SECONDS = _int("EMBEDDING_TIMEOUT_SECONDS", 6)

# ---------------------------------------------------------------- Memory + learning
MEMORY_MAX_PER_CONTACT = _int("MEMORY_MAX_PER_CONTACT", 200)  # oldest / least important are pruned beyond this
MEMORY_TOP_K = _int("MEMORY_TOP_K", 5)  # memories put into one prompt
MEMORY_EPISODES = _bool("MEMORY_EPISODES", True)  # remember short, redacted quotes of what the CONTACT said
MEMORY_EPISODE_TTL_DAYS = _int("MEMORY_EPISODE_TTL_DAYS", 45)
STYLE_LEARNING = _bool("STYLE_LEARNING", True)  # learn how each contact (and you) write; per-contact switch in the UI

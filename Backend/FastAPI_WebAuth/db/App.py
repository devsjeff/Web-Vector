import uuid
from datetime import datetime, timedelta, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    and_,
    delete,
    desc,
    func,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert
from sqlalchemy.orm import Mapped, mapped_column

from FastAPI_WebAuth.Common_configs import MEMORY_MAX_PER_CONTACT
from FastAPI_WebAuth.db.web_db import AsyncSessionLocal, Base, engine
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.embeddings import LOCAL_SOURCE
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.memory_engine import rank_memories
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.prompt_builder import (
    detect_contact_relationship,
    is_indian_context,
    relationship_info,
)
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.style_learning import (
    confidence as style_confidence,
    normalize_profile,
)

Async_session = AsyncSessionLocal

FIELD_COLUMNS = ("language", "roleIdentity", "memoryContext", "rulesInstructions", "responseStyle")


class WhatsappConfig(Base):
    """
    Global default settings per user (email).
    When no contact-specific override is found, the assistant falls back to this configuration.
    """

    __tablename__ = "whatsapp_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    language: Mapped[dict] = mapped_column(JSONB, nullable=False)
    role_identity: Mapped[dict] = mapped_column(JSONB, nullable=False)
    memory_context: Mapped[dict] = mapped_column(JSONB, nullable=False)
    rules_instructions: Mapped[dict] = mapped_column(JSONB, nullable=False)
    response_style: Mapped[dict] = mapped_column(JSONB, nullable=False)
    task: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def to_dict(self) -> dict:
        return {
            "language": self.language,
            "roleIdentity": self.role_identity,
            "memoryContext": self.memory_context,
            "rulesInstructions": self.rules_instructions,
            "responseStyle": self.response_style,
            "task": self.task,
        }


class ContactConfig(Base):
    """
    Per-contact custom persona and style settings.
    Allows unique tone (e.g. sarcastic, witty, playful roast), custom instructions,
    and behavior per WhatsApp phone number. If enabled=False or fields missing,
    assistant automatically falls back to global WhatsappConfig.
    """

    __tablename__ = "contact_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    whatsapp_number: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    tone_style: Mapped[str] = mapped_column(String(50), default="auto", nullable=False)
    relationship: Mapped[str] = mapped_column(String(20), default="auto", server_default="auto", nullable=False)
    learn_style: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"), nullable=False)
    indian_style: Mapped[str] = mapped_column(String(8), default="auto", server_default="auto", nullable=False)
    language: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    role_identity: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    memory_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    rules_instructions: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    response_style: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    task: Mapped[str] = mapped_column(Text, default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("idx_contact_email_number", "email", "whatsapp_number", unique=True),
    )

    def to_dict(self) -> dict:
        return {
            "whatsappNumber": self.whatsapp_number,
            "contactName": self.contact_name or "",
            "enabled": self.enabled,
            "toneStyle": self.tone_style,
            "relationship": self.relationship or "auto",
            "learnStyle": True if self.learn_style is None else bool(self.learn_style),
            "indianStyle": self.indian_style or "auto",
            "language": self.language,
            "roleIdentity": self.role_identity,
            "memoryContext": self.memory_context,
            "rulesInstructions": self.rules_instructions,
            "responseStyle": self.response_style,
            "task": self.task,
            "notes": self.notes,
            "updatedAt": self.updated_at.isoformat() if self.updated_at else None,
        }


class ContactChatStat(Base):
    """
    Tracks conversation statistics per contact:
    Number of chats/messages, last interaction, and contact identity.
    """

    __tablename__ = "contact_chat_stats"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    whatsapp_number: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    chat_count: Mapped[int] = mapped_column(default=0, nullable=False)
    last_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("idx_stat_email_number", "email", "whatsapp_number", unique=True),
    )

    def to_dict(self) -> dict:
        return {
            "whatsappNumber": self.whatsapp_number,
            "contactName": self.contact_name or "",
            "chatCount": self.chat_count,
            "lastMessage": self.last_message,
            "updatedAt": self.updated_at.isoformat() if self.updated_at else None,
        }


class ChatMemories(Base):
    """
    Long-term memory per (account email, contact number). 768-dim vectors in pgvector.

    kind        fact | event | commitment | episode | note | turn(legacy rows from before the safe-memory rewrite)
    fact_key    same key = the newer fact REPLACES the older (name, location, diet, birthday ...)
    importance  0..1, used for ranking and for deciding what to prune first
    pinned      core facts that are always offered to the prompt (name, allergies, birthday) and never pruned
    source      contact (extracted from what they said) | owner (typed in the dashboard) | legacy
    embedding_source  which engine made the vector; vectors of different engines are never compared
    expires_at  short-lived items (reminders, episodes) disappear on their own
    """

    __tablename__ = "memory"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(100), index=True, nullable=False, default="")
    whatsapp_number: Mapped[str] = mapped_column(String(50), index=True, nullable=False, default="")
    chatId: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    sender_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    contact_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    memory_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    embedding: Mapped[list[float]] = mapped_column(Vector(768), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="fact", server_default="turn")
    fact_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    importance: Mapped[float] = mapped_column(Float, nullable=False, default=0.3, server_default="0.3")
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    hits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    source: Mapped[str] = mapped_column(String(12), nullable=False, default="contact", server_default="legacy")
    embedding_source: Mapped[str] = mapped_column(String(60), nullable=False, default="", server_default="")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_memory_contact_key", "email", "whatsapp_number", "fact_key"),)

    def to_dict(self, include_embedding: bool = False) -> dict:
        data = {
            "id": self.id,
            "email": self.email,
            "whatsappNumber": self.whatsapp_number,
            "chatId": self.chatId,
            "senderText": self.sender_text,
            "contactText": self.contact_text,
            "memoryText": self.memory_text,
            "kind": self.kind,
            "factKey": self.fact_key,
            "importance": self.importance,
            "pinned": bool(self.pinned),
            "hits": self.hits,
            "source": self.source,
            "embeddingSource": self.embedding_source or "",
            "createdAt": self.created_at.isoformat() if self.created_at else None,
            "lastSeenAt": self.last_seen_at.isoformat() if self.last_seen_at else None,
            "expiresAt": self.expires_at.isoformat() if self.expires_at else None,
        }
        if include_embedding:
            data["embedding"] = [float(x) for x in self.embedding]
            data["createdAt"] = self.created_at
            data["lastSeenAt"] = self.last_seen_at
            data["expiresAt"] = self.expires_at
        return data


class ContactStyleProfile(Base):
    """What the assistant has LEARNED about how a contact (and the owner) writes. Numbers only - no message text."""

    __tablename__ = "contact_style_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    whatsapp_number: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    profile: Mapped[dict] = mapped_column(JSONB, nullable=False)
    message_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (Index("idx_style_profile_email_number", "email", "whatsapp_number", unique=True),)


class StyleExample(Base):
    """One real exchange: what the contact said -> how the OWNER replied (auto-captured) or how they want replies taught."""

    __tablename__ = "style_examples"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    whatsapp_number: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    contact_says: Mapped[str] = mapped_column(Text, nullable=False, default="")
    you_reply: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="auto")  # auto | taught
    message_id: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("idx_style_example_msg", "email", "whatsapp_number", "message_id", unique=True),)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "whatsappNumber": self.whatsapp_number,
            "contactSays": self.contact_says,
            "youReply": self.you_reply,
            "source": self.source,
            "createdAt": self.created_at.isoformat() if self.created_at else None,
        }


# ============================================================================
# Global WhatsApp Config CRUD
# ============================================================================

async def Save_WhatsappConfig(user_id: int, email: str, config: dict) -> bool:
    values = {
        "user_id": user_id,
        "email": email,
        "language": config.get("language") or {"mode": "english", "customText": ""},
        "role_identity": config.get("roleIdentity") or {"mode": "personal", "customText": ""},
        "memory_context": config.get("memoryContext") or {"mode": "default", "customText": ""},
        "rules_instructions": config.get("rulesInstructions") or {"mode": "default", "customText": ""},
        "response_style": config.get("responseStyle") or {"mode": "default", "customText": ""},
        "task": config.get("task", ""),
    }
    update_values = {k: v for k, v in values.items() if k not in ("user_id", "email")}
    update_values["updated_at"] = func.now()

    stmt = pg_insert(WhatsappConfig).values(**values)
    stmt = stmt.on_conflict_do_update(index_elements=[WhatsappConfig.email], set_=update_values)

    async with Async_session() as session:
        try:
            await session.execute(stmt)
            await session.commit()
            return True
        except Exception as e:
            await session.rollback()
            print(f"[db] Save_WhatsappConfig failed: {e}")
            return False


async def Read_WhatsappConfig(email: str) -> dict | None:
    try:
        async with Async_session() as session:
            result = await session.execute(select(WhatsappConfig).where(WhatsappConfig.email == email))
            row = result.scalar_one_or_none()
            return row.to_dict() if row else None
    except Exception as e:
        print(f"[db] Read_WhatsappConfig failed: {e}")
        return None


# ============================================================================
# Contact Custom Persona CRUD (Per-number style, tone like sarcasm, rules)
# ============================================================================

async def Save_ContactConfig(user_id: int, email: str, whatsapp_number: str, config: dict) -> bool:
    clean_number = (whatsapp_number or "").strip()
    if not clean_number:
        return False

    values = {
        "user_id": user_id,
        "email": email,
        "whatsapp_number": clean_number,
        "contact_name": config.get("contactName") or None,
        "enabled": config.get("enabled", True),
        "tone_style": config.get("toneStyle") or "auto",
        "relationship": config.get("relationship") or "auto",
        "learn_style": bool(config.get("learnStyle", True)),
        "indian_style": config.get("indianStyle") or "auto",
        "language": config.get("language"),
        "role_identity": config.get("roleIdentity"),
        "memory_context": config.get("memoryContext"),
        "rules_instructions": config.get("rulesInstructions"),
        "response_style": config.get("responseStyle"),
        "task": config.get("task", ""),
        "notes": config.get("notes", ""),
    }
    update_values = {k: v for k, v in values.items() if k not in ("user_id", "email", "whatsapp_number")}
    update_values["updated_at"] = func.now()

    stmt = pg_insert(ContactConfig).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[ContactConfig.email, ContactConfig.whatsapp_number],
        set_=update_values,
    )

    async with Async_session() as session:
        try:
            await session.execute(stmt)
            await session.commit()
            return True
        except Exception as e:
            await session.rollback()
            print(f"[db] Save_ContactConfig failed: {e}")
            return False


async def Read_ContactConfig(email: str, whatsapp_number: str) -> dict | None:
    clean_number = (whatsapp_number or "").strip()
    if not clean_number:
        return None
    try:
        async with Async_session() as session:
            result = await session.execute(
                select(ContactConfig).where(
                    ContactConfig.email == email,
                    ContactConfig.whatsapp_number == clean_number,
                )
            )
            row = result.scalar_one_or_none()
            return row.to_dict() if row else None
    except Exception as e:
        print(f"[db] Read_ContactConfig failed: {e}")
        return None


async def List_ContactConfigs(email: str) -> list[dict]:
    try:
        async with Async_session() as session:
            result = await session.execute(
                select(ContactConfig).where(ContactConfig.email == email).order_by(desc(ContactConfig.updated_at))
            )
            return [row.to_dict() for row in result.scalars().all()]
    except Exception as e:
        print(f"[db] List_ContactConfigs failed: {e}")
        return []


async def Delete_ContactConfig(email: str, whatsapp_number: str) -> bool:
    clean_number = (whatsapp_number or "").strip()
    try:
        async with Async_session() as session:
            await session.execute(
                delete(ContactConfig).where(
                    ContactConfig.email == email,
                    ContactConfig.whatsapp_number == clean_number,
                )
            )
            await session.commit()
            return True
    except Exception as e:
        print(f"[db] Delete_ContactConfig failed: {e}")
        return False


async def Delete_AllContactConfigs(email: str) -> int:
    """Deletes all custom contact configs for this user so all contacts revert to global settings."""
    try:
        async with Async_session() as session:
            result = await session.execute(
                delete(ContactConfig).where(ContactConfig.email == email)
            )
            await session.commit()
            return result.rowcount or 0
    except Exception as e:
        print(f"[db] Delete_AllContactConfigs failed: {e}")
        return 0



# ============================================================================
# Contact Chat Statistics & Number Counter
# ============================================================================

async def Record_ContactMessage(email: str, whatsapp_number: str, contact_name: str | None = None, message_text: str = "") -> None:
    clean_number = (whatsapp_number or "").strip()
    if not clean_number:
        return

    clean_preview = (message_text or "").strip()[:200]

    stmt = pg_insert(ContactChatStat).values(
        email=email,
        whatsapp_number=clean_number,
        contact_name=contact_name,
        chat_count=1,
        last_message=clean_preview,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[ContactChatStat.email, ContactChatStat.whatsapp_number],
        set_={
            "chat_count": ContactChatStat.chat_count + 1,
            "last_message": clean_preview or ContactChatStat.last_message,
            "contact_name": contact_name or ContactChatStat.contact_name,
            "updated_at": func.now(),
        },
    )

    async with Async_session() as session:
        try:
            await session.execute(stmt)
            await session.commit()
        except Exception as e:
            await session.rollback()
            print(f"[db] Record_ContactMessage failed: {e}")


async def List_ContactsSummary(email: str) -> list[dict]:
    """
    Aggregated contacts for the dashboard: number, name, relationship, chats, memories, custom settings,
    and how much the assistant has learned about how they write.
    """
    try:
        async with Async_session() as session:
            stats_res = await session.execute(
                select(ContactChatStat).where(ContactChatStat.email == email).order_by(desc(ContactChatStat.updated_at))
            )
            stats = {s.whatsapp_number: s for s in stats_res.scalars().all()}

            cfg_res = await session.execute(select(ContactConfig).where(ContactConfig.email == email))
            configs = {c.whatsapp_number: c for c in cfg_res.scalars().all()}

            mem_counts_res = await session.execute(
                select(ChatMemories.whatsapp_number, func.count(ChatMemories.id))
                .where(ChatMemories.email == email, ChatMemories.kind != "turn")
                .group_by(ChatMemories.whatsapp_number)
            )
            mem_counts = dict(mem_counts_res.all())

            prof_res = await session.execute(select(ContactStyleProfile).where(ContactStyleProfile.email == email))
            profiles = {p.whatsapp_number: normalize_profile(p.profile) for p in prof_res.scalars().all()}

            all_numbers = set(stats) | set(configs) | set(mem_counts) | set(profiles)

            results = []
            for num in all_numbers:
                stat = stats.get(num)
                cfg = configs.get(num)
                profile = profiles.get(num)

                contact_name = (cfg.contact_name if cfg and cfg.contact_name else None) or (stat.contact_name if stat else "") or ""
                updated_at = stat.updated_at if stat else (cfg.updated_at if cfg else None)

                chosen = (cfg.relationship if cfg and cfg.enabled else "auto") or "auto"
                rel = relationship_info(chosen) if chosen != "auto" else detect_contact_relationship(contact_name)
                cfg_dict = cfg.to_dict() if cfg else None

                results.append({
                    "whatsappNumber": num,
                    "contactName": contact_name,
                    "relationship": rel["category"],
                    "relationshipLabel": rel["detected_label"],
                    "relationshipAuto": chosen == "auto",
                    "chatCount": stat.chat_count if stat else 0,
                    "memoryCount": mem_counts.get(num, 0),
                    "hasCustomConfig": bool(cfg and cfg.enabled),
                    "toneStyle": cfg.tone_style if cfg else "global",
                    "learnStyle": True if not cfg else bool(cfg.learn_style),
                    "learnedMessages": profile["n"] if profile else 0,
                    "learnedConfidence": style_confidence(profile) if profile else 0.0,
                    "indian": is_indian_context(num, None, cfg_dict, profile),
                    "lastMessage": stat.last_message if stat else "",
                    "updatedAt": updated_at.isoformat() if updated_at else None,
                })

            results.sort(key=lambda x: (x["updatedAt"] or "", x["chatCount"]), reverse=True)
            return results
    except Exception as e:  # noqa: BLE001
        print(f"[db] List_ContactsSummary failed: {e}")
        return []


async def Update_ContactName(email: str, whatsapp_number: str, contact_name: str) -> bool:
    """Updates or syncs contact name across ContactChatStat and ContactConfig."""
    clean_number = (whatsapp_number or "").strip()
    clean_name = (contact_name or "").strip()
    if not clean_number:
        return False

    async with Async_session() as session:
        try:
            # 1. Update ContactChatStat if exists, or insert new stat entry
            stat_stmt = pg_insert(ContactChatStat).values(
                email=email,
                whatsapp_number=clean_number,
                contact_name=clean_name,
                chat_count=0,
                last_message="",
            )
            stat_stmt = stat_stmt.on_conflict_do_update(
                index_elements=[ContactChatStat.email, ContactChatStat.whatsapp_number],
                set_={
                    "contact_name": clean_name,
                    "updated_at": func.now(),
                },
            )
            await session.execute(stat_stmt)

            # 2. Update ContactConfig if exists
            await session.execute(
                update(ContactConfig)
                .where(ContactConfig.email == email, ContactConfig.whatsapp_number == clean_number)
                .values(contact_name=clean_name, updated_at=func.now())
            )

            await session.commit()
            return True
        except Exception as e:
            await session.rollback()
            print(f"[db] Update_ContactName failed: {e}")
            return False


# ============================================================================
# Schema upgrades (existing databases keep working: every statement is idempotent and runs on its own)
# ============================================================================

_SCHEMA_UPGRADES = [
    # --- memory: columns from the first version
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS email VARCHAR(100) DEFAULT ''",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS whatsapp_number VARCHAR(50) DEFAULT ''",
    'ALTER TABLE memory ADD COLUMN IF NOT EXISTS "chatId" VARCHAR(100) DEFAULT \'\'',
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS sender_text TEXT DEFAULT ''",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS contact_text TEXT DEFAULT ''",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS memory_text TEXT DEFAULT ''",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()",
    "CREATE INDEX IF NOT EXISTS ix_memory_email ON memory (email)",
    "CREATE INDEX IF NOT EXISTS ix_memory_whatsapp_number ON memory (whatsapp_number)",
    # --- memory: safe-memory columns. Rows that already exist are the old raw turns, so they default to kind='turn'.
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS kind VARCHAR(20) NOT NULL DEFAULT 'turn'",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS fact_key VARCHAR(160)",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS importance DOUBLE PRECISION NOT NULL DEFAULT 0.3",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS pinned BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS hits INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS source VARCHAR(12) NOT NULL DEFAULT 'legacy'",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS embedding_source VARCHAR(60) NOT NULL DEFAULT ''",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()",
    "ALTER TABLE memory ADD COLUMN IF NOT EXISTS expires_at TIMESTAMP WITH TIME ZONE",
    "CREATE INDEX IF NOT EXISTS ix_memory_contact_key ON memory (email, whatsapp_number, fact_key)",
    # Approximate nearest-neighbour index for cosine search (pgvector >= 0.5). Skipped silently on older versions.
    "CREATE INDEX IF NOT EXISTS ix_memory_embedding_hnsw ON memory USING hnsw (embedding vector_cosine_ops)",
    # --- contacts
    "ALTER TABLE contact_chat_stats ADD COLUMN IF NOT EXISTS contact_name VARCHAR(100)",
    "ALTER TABLE contact_chat_stats ADD COLUMN IF NOT EXISTS last_message VARCHAR(255) DEFAULT ''",
    "ALTER TABLE contact_configs ADD COLUMN IF NOT EXISTS contact_name VARCHAR(100)",
    "ALTER TABLE contact_configs ADD COLUMN IF NOT EXISTS relationship VARCHAR(20) NOT NULL DEFAULT 'auto'",
    "ALTER TABLE contact_configs ADD COLUMN IF NOT EXISTS learn_style BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE contact_configs ADD COLUMN IF NOT EXISTS indian_style VARCHAR(8) NOT NULL DEFAULT 'auto'",
]


async def reconcile_all_tables(target_engine=None) -> None:
    """Brings tables created by an older version up to date. A statement that does not apply (for example the vector index
    on a server without pgvector) is skipped on its own and never blocks the others. `target_engine` is for tests."""
    eng = target_engine or engine
    for statement in _SCHEMA_UPGRADES:
        try:
            async with eng.begin() as conn:
                await conn.execute(text(statement))
        except Exception:  # noqa: BLE001 - e.g. table missing, no pgvector, SQLite in tests
            pass


async def reconcile_memory_table() -> None:
    """Kept for older callers."""
    await reconcile_all_tables()


# ============================================================================
# Memory storage (safe + semantic)
# ============================================================================

DUPLICATE_DISTANCE = 0.06  # cosine distance below this means "the same thing said again"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _number(whatsapp_number: str, chat_id: str = "") -> str:
    clean = (whatsapp_number or "").strip()
    if not clean:
        clean = chat_id.split("@")[0] if chat_id else "default"
    return clean


async def _prune(session, email: str, number: str) -> None:
    """Forget what expired, then trim to MEMORY_MAX_PER_CONTACT (least important and oldest first; pinned and owner notes stay)."""
    scope = and_(ChatMemories.email == email, ChatMemories.whatsapp_number == number)
    await session.execute(
        delete(ChatMemories).where(scope, ChatMemories.expires_at.is_not(None), ChatMemories.expires_at <= _now())
    )
    total = (await session.execute(select(func.count()).select_from(ChatMemories).where(scope))).scalar_one()
    excess = total - MEMORY_MAX_PER_CONTACT
    if excess > 0:
        doomed = (
            await session.execute(
                select(ChatMemories.id)
                .where(scope, ChatMemories.pinned.is_(False), ChatMemories.source != "owner")
                .order_by(ChatMemories.importance.asc(), ChatMemories.last_seen_at.asc())
                .limit(excess)
            )
        ).scalars().all()
        if doomed:
            await session.execute(delete(ChatMemories).where(ChatMemories.id.in_(doomed)))
    await session.commit()


async def Save_MemoryItem(
    email: str,
    whatsapp_number: str,
    *,
    text: str,
    embedding: list[float],
    embedding_source: str = LOCAL_SOURCE,
    kind: str = "fact",
    key: str | None = None,
    importance: float = 0.3,
    pinned: bool = False,
    ttl_days: int | None = None,
    source: str = "contact",
    chat_id: str = "",
) -> str:
    """
    Stores ONE already-screened memory. Returns 'inserted', 'updated' (a keyed fact was replaced by newer information),
    'refreshed' (the same thing was said again) or 'failed'.
    """
    number = _number(whatsapp_number, chat_id)
    expires = _now() + timedelta(days=ttl_days) if ttl_days else None
    scope = and_(ChatMemories.email == email, ChatMemories.whatsapp_number == number)

    async with Async_session() as session:
        try:
            existing = None
            if key:
                existing = (
                    await session.execute(select(ChatMemories).where(scope, ChatMemories.fact_key == key).limit(1))
                ).scalars().first()
            elif embedding_source:
                distance = ChatMemories.embedding.cosine_distance(embedding)
                nearest = (
                    await session.execute(
                        select(ChatMemories, distance.label("distance"))
                        .where(scope, ChatMemories.kind == kind, ChatMemories.embedding_source == embedding_source)
                        .order_by(distance)
                        .limit(1)
                    )
                ).first()
                if nearest is not None and nearest.distance is not None and nearest.distance < DUPLICATE_DISTANCE:
                    existing = nearest[0]

            if existing is not None:
                same = existing.memory_text.strip().lower() == text.strip().lower()
                existing.hits = (existing.hits or 0) + 1
                existing.last_seen_at = _now()
                existing.importance = max(existing.importance or 0.0, importance)
                existing.pinned = bool(existing.pinned) or pinned
                if expires and (existing.expires_at is None or expires > existing.expires_at):
                    existing.expires_at = expires
                if not same:
                    existing.memory_text = text
                    existing.sender_text = text
                    existing.embedding = embedding
                    existing.embedding_source = embedding_source
                    existing.kind = kind
                await session.commit()
                return "refreshed" if same else "updated"

            session.add(
                ChatMemories(
                    email=email,
                    whatsapp_number=number,
                    chatId=chat_id or number,
                    sender_text=text,
                    contact_text="",
                    memory_text=text,
                    embedding=embedding,
                    kind=kind,
                    fact_key=key,
                    importance=importance,
                    pinned=pinned,
                    source=source,
                    embedding_source=embedding_source,
                    expires_at=expires,
                )
            )
            await session.commit()
            await _prune(session, email, number)
            return "inserted"
        except Exception as e:  # noqa: BLE001
            await session.rollback()
            print(f"[db] Save_MemoryItem failed: {e}")
            return "failed"


async def Save_ChatMemory(
    email: str,
    whatsapp_number: str,
    embedding: list[float],
    sender_text: str = "",
    contact_text: str = "",
    memory_text: str = "",
    chatId: str = "",
    embedding_source: str = "",
) -> bool:
    """Older entry point: stores one note. New code uses Save_MemoryItem (which takes the screened text, kind and key)."""
    text_value = memory_text or sender_text
    if not text_value.strip():
        return False
    result = await Save_MemoryItem(
        email,
        whatsapp_number,
        text=text_value,
        embedding=embedding,
        embedding_source=embedding_source,
        kind="note",
        importance=0.8,
        source="owner",
        chat_id=chatId,
    )
    return result != "failed"


async def Search_ChatMemories(
    email: str,
    whatsapp_number: str,
    query_embedding: list[float],
    limit: int = 5,
    *,
    query_text: str = "",
    embedding_source: str | None = None,
    touch: bool = False,
) -> list[dict]:
    """
    The memories to put into one prompt, best first. Candidates = nearest neighbours made by the SAME embedding engine
    (pgvector cosine) + pinned + recent; then ranked by meaning, keywords, importance and recency (memory_engine.rank_memories).
    `touch=True` counts the returned memories as used (hits).
    """
    number = (whatsapp_number or "").strip()
    scope = and_(
        ChatMemories.email == email,
        ChatMemories.whatsapp_number == number,
        or_(ChatMemories.expires_at.is_(None), ChatMemories.expires_at > _now()),
        ChatMemories.kind != "turn",
    )
    try:
        async with Async_session() as session:
            rows: dict[int, ChatMemories] = {}
            if embedding_source and query_embedding:
                try:
                    nearest = await session.execute(
                        select(ChatMemories)
                        .where(scope, ChatMemories.embedding_source == embedding_source)
                        .order_by(ChatMemories.embedding.cosine_distance(query_embedding))
                        .limit(40)
                    )
                    rows.update({r.id: r for r in nearest.scalars().all()})
                except Exception as e:  # noqa: BLE001 - no pgvector operator: keyword + recency still work below
                    await session.rollback()
                    print(f"[db] vector search unavailable, using keyword ranking: {e}")
            recent = await session.execute(
                select(ChatMemories)
                .where(scope)
                .order_by(ChatMemories.pinned.desc(), ChatMemories.last_seen_at.desc())
                .limit(60)
            )
            rows.update({r.id: r for r in recent.scalars().all()})

            ranked = rank_memories(
                query_text,
                query_embedding,
                embedding_source,
                [r.to_dict(include_embedding=True) for r in rows.values()],
                limit=limit,
            )
            for item in ranked:
                item.pop("embedding", None)
                for field in ("createdAt", "lastSeenAt", "expiresAt"):
                    if item.get(field) is not None:
                        item[field] = item[field].isoformat()

            if touch and ranked:
                await session.execute(
                    update(ChatMemories).where(ChatMemories.id.in_([m["id"] for m in ranked])).values(hits=ChatMemories.hits + 1)
                )
                await session.commit()
            return ranked
    except Exception as e:  # noqa: BLE001
        print(f"[db] Search_ChatMemories failed: {e}")
        return []


async def List_ChatMemories(
    email: str,
    whatsapp_number: str | None = None,
    limit: int = 50,
    kind: str | None = None,
) -> list[dict]:
    """Memories for a contact or the whole account: pinned first, then newest."""
    try:
        async with Async_session() as session:
            stmt = select(ChatMemories).where(ChatMemories.email == email)
            if whatsapp_number:
                stmt = stmt.where(ChatMemories.whatsapp_number == whatsapp_number.strip())
            if kind:
                stmt = stmt.where(ChatMemories.kind == kind)
            stmt = stmt.order_by(ChatMemories.pinned.desc(), desc(ChatMemories.id)).limit(limit)
            res = await session.execute(stmt)
            return [r.to_dict() for r in res.scalars().all()]
    except Exception as e:  # noqa: BLE001
        print(f"[db] List_ChatMemories failed: {e}")
        return []


async def Memory_Stats(email: str) -> dict:
    """Numbers for the dashboard header."""
    empty = {"total": 0, "byKind": {}, "pinned": 0, "legacyTurns": 0, "embeddingEngines": {}, "contacts": 0}
    try:
        async with Async_session() as session:
            scope = ChatMemories.email == email
            kinds = dict((await session.execute(select(ChatMemories.kind, func.count()).where(scope).group_by(ChatMemories.kind))).all())
            engines = dict(
                (await session.execute(
                    select(ChatMemories.embedding_source, func.count()).where(scope, ChatMemories.kind != "turn").group_by(ChatMemories.embedding_source)
                )).all()
            )
            pinned = (await session.execute(select(func.count()).select_from(ChatMemories).where(scope, ChatMemories.pinned.is_(True)))).scalar_one()
            contacts = (await session.execute(select(func.count(func.distinct(ChatMemories.whatsapp_number))).where(scope))).scalar_one()
            return {
                "total": sum(kinds.values()),
                "byKind": kinds,
                "pinned": pinned,
                "legacyTurns": kinds.get("turn", 0),
                "embeddingEngines": {k or "unknown": v for k, v in engines.items()},
                "contacts": contacts,
            }
    except Exception as e:  # noqa: BLE001
        print(f"[db] Memory_Stats failed: {e}")
        return empty


async def Update_ChatMemory(
    memory_id: int,
    email: str,
    *,
    pinned: bool | None = None,
    text: str | None = None,
    embedding: list[float] | None = None,
    embedding_source: str | None = None,
) -> bool:
    values: dict = {}
    if pinned is not None:
        values["pinned"] = pinned
    if text is not None and embedding is not None:
        values.update(memory_text=text, sender_text=text, embedding=embedding, embedding_source=embedding_source or "", source="owner")
    if not values:
        return False
    try:
        async with Async_session() as session:
            result = await session.execute(
                update(ChatMemories).where(ChatMemories.id == memory_id, ChatMemories.email == email).values(**values)
            )
            await session.commit()
            return bool(result.rowcount)
    except Exception as e:  # noqa: BLE001
        print(f"[db] Update_ChatMemory failed: {e}")
        return False


async def Delete_ChatMemory(memory_id: int, email: str) -> bool:
    """True only if a memory of THIS account was actually deleted."""
    try:
        async with Async_session() as session:
            result = await session.execute(
                delete(ChatMemories).where(ChatMemories.id == memory_id, ChatMemories.email == email)
            )
            await session.commit()
            return bool(result.rowcount)
    except Exception as e:  # noqa: BLE001
        print(f"[db] Delete_ChatMemory failed: {e}")
        return False


async def Delete_ContactMemories(email: str, whatsapp_number: str, kind: str | None = None) -> int:
    """'Forget this person' (everything) or 'purge the old raw turns' (kind='turn'). Pinned notes the owner typed survive kind='turn'."""
    try:
        async with Async_session() as session:
            stmt = delete(ChatMemories).where(
                ChatMemories.email == email, ChatMemories.whatsapp_number == whatsapp_number.strip()
            )
            if kind:
                stmt = stmt.where(ChatMemories.kind == kind)
            result = await session.execute(stmt)
            await session.commit()
            return result.rowcount or 0
    except Exception as e:  # noqa: BLE001
        print(f"[db] Delete_ContactMemories failed: {e}")
        return 0


# ============================================================================
# Learned style (profile + examples)
# ============================================================================

async def Read_StyleProfile(email: str, whatsapp_number: str) -> dict | None:
    try:
        async with Async_session() as session:
            row = (
                await session.execute(
                    select(ContactStyleProfile).where(
                        ContactStyleProfile.email == email, ContactStyleProfile.whatsapp_number == whatsapp_number.strip()
                    )
                )
            ).scalar_one_or_none()
            return normalize_profile(row.profile) if row else None
    except Exception as e:  # noqa: BLE001
        print(f"[db] Read_StyleProfile failed: {e}")
        return None


async def Save_StyleProfile(email: str, whatsapp_number: str, profile: dict) -> bool:
    number = whatsapp_number.strip()
    if not number:
        return False
    stmt = pg_insert(ContactStyleProfile).values(
        email=email, whatsapp_number=number, profile=profile, message_count=int(profile.get("n", 0))
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[ContactStyleProfile.email, ContactStyleProfile.whatsapp_number],
        set_={"profile": profile, "message_count": int(profile.get("n", 0)), "updated_at": func.now()},
    )
    async with Async_session() as session:
        try:
            await session.execute(stmt)
            await session.commit()
            return True
        except Exception as e:  # noqa: BLE001
            await session.rollback()
            print(f"[db] Save_StyleProfile failed: {e}")
            return False


async def Reset_StyleLearning(email: str, whatsapp_number: str) -> bool:
    """Forget what was learned about this contact: the profile and the auto-captured examples. Examples the owner taught stay."""
    number = whatsapp_number.strip()
    try:
        async with Async_session() as session:
            await session.execute(
                delete(ContactStyleProfile).where(
                    ContactStyleProfile.email == email, ContactStyleProfile.whatsapp_number == number
                )
            )
            await session.execute(
                delete(StyleExample).where(
                    StyleExample.email == email, StyleExample.whatsapp_number == number, StyleExample.source == "auto"
                )
            )
            await session.commit()
            return True
    except Exception as e:  # noqa: BLE001
        print(f"[db] Reset_StyleLearning failed: {e}")
        return False


MAX_AUTO_EXAMPLES = 40
MAX_TAUGHT_EXAMPLES = 20


async def Save_StyleExamples(email: str, whatsapp_number: str, examples: list[dict], source: str = "auto") -> int:
    """Stores exchanges (duplicates by message id are ignored) and keeps only the newest ones. Returns how many were new."""
    number = whatsapp_number.strip()
    if not number or not examples:
        return 0
    added = 0
    async with Async_session() as session:
        try:
            for ex in examples:
                stmt = pg_insert(StyleExample).values(
                    email=email,
                    whatsapp_number=number,
                    contact_says=ex["contactSays"],
                    you_reply=ex["youReply"],
                    source=source,
                    message_id=ex.get("messageId") or f"{source}:{uuid.uuid4().hex}",
                )
                stmt = stmt.on_conflict_do_nothing(index_elements=[StyleExample.email, StyleExample.whatsapp_number, StyleExample.message_id])
                result = await session.execute(stmt)
                added += result.rowcount or 0

            keep = MAX_AUTO_EXAMPLES if source == "auto" else MAX_TAUGHT_EXAMPLES
            old_ids = (
                await session.execute(
                    select(StyleExample.id)
                    .where(StyleExample.email == email, StyleExample.whatsapp_number == number, StyleExample.source == source)
                    .order_by(desc(StyleExample.id))
                    .offset(keep)
                )
            ).scalars().all()
            if old_ids:
                await session.execute(delete(StyleExample).where(StyleExample.id.in_(old_ids)))
            await session.commit()
            return added
        except Exception as e:  # noqa: BLE001
            await session.rollback()
            print(f"[db] Save_StyleExamples failed: {e}")
            return 0


async def List_StyleExamples(email: str, whatsapp_number: str, limit: int = 40) -> list[dict]:
    try:
        async with Async_session() as session:
            res = await session.execute(
                select(StyleExample)
                .where(StyleExample.email == email, StyleExample.whatsapp_number == whatsapp_number.strip())
                .order_by(StyleExample.source.desc(), desc(StyleExample.id))  # 'taught' sorts before 'auto'
                .limit(limit)
            )
            return [r.to_dict() for r in res.scalars().all()]
    except Exception as e:  # noqa: BLE001
        print(f"[db] List_StyleExamples failed: {e}")
        return []


async def Delete_StyleExample(example_id: int, email: str) -> bool:
    try:
        async with Async_session() as session:
            result = await session.execute(delete(StyleExample).where(StyleExample.id == example_id, StyleExample.email == email))
            await session.commit()
            return bool(result.rowcount)
    except Exception as e:  # noqa: BLE001
        print(f"[db] Delete_StyleExample failed: {e}")
        return False


# Legacy compatibility functions
async def ChatMemo_Write(chatId: str, Embedding: list[float], Sender_text: str = "Default", Contact_text: str = "Default") -> bool:
    return await Save_ChatMemory(
        email="",
        whatsapp_number=chatId,
        embedding=Embedding,
        sender_text=Sender_text,
        contact_text=Contact_text,
        chatId=chatId,
    )


async def Read_ChatMemo(chatid: str) -> list[ChatMemories]:
    try:
        async with Async_session() as session:
            result = await session.execute(select(ChatMemories).where(ChatMemories.chatId == chatid))
            return list(result.scalars().all())
    except Exception:
        return []

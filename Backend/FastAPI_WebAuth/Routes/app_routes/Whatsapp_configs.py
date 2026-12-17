from fastapi import APIRouter, HTTPException, Request, Query

from FastAPI_WebAuth.Auth.jwt import Verify_decode_token
from FastAPI_WebAuth.Routes.config import limiter
from FastAPI_WebAuth.Routes.Types_pydantic import (
    Configs_type,
    ContactConfigType,
    MemoryCreateType,
    MemoryUpdateType,
    ContactNameSyncType,
    PreviewReplyType,
    StyleExampleType,
)
from FastAPI_WebAuth.db.App import (
    Save_WhatsappConfig,
    Read_WhatsappConfig,
    Save_ContactConfig,
    Read_ContactConfig,
    Delete_ContactConfig,
    Delete_AllContactConfigs,
    List_ContactConfigs,
    List_ContactsSummary,
    Update_ContactName,
    Save_MemoryItem,
    Search_ChatMemories,
    List_ChatMemories,
    Memory_Stats,
    Update_ChatMemory,
    Delete_ChatMemory,
    Delete_ContactMemories,
    Read_StyleProfile,
    Reset_StyleLearning,
    Save_StyleExamples,
    List_StyleExamples,
    Delete_StyleExample,
)
from FastAPI_WebAuth.db.web_db import get_user_by_email
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.embeddings import current_engine, generate_embedding_ex, tokenize
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.memory_safety import prepare_for_storage
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.prompt_builder import (
    DEFAULT_ASSISTANT_CONFIG,
    LANGUAGE_LABELS,
    RELATIONSHIP_CATEGORIES,
    TONE_CATALOG,
    build_messages,
    build_system_prompt,
    detect_contact_relationship,
    explain_choices,
    relationship_info,
)
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.style_learning import pick_examples, summarize_profile
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.WhatsappAi import LLMNotConfigured, generate_reply, llm_ready

APP_ROUTER = APIRouter()


def _email_from_cookie(request: Request) -> str:
    """The login cookie holds a JWT whose `sub` is the user's email. 401 if missing / invalid."""
    token = request.cookies.get("access_token")
    if token is None:
        raise HTTPException(status_code=401, detail="Not logged in")
    payload = Verify_decode_token(token)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Not logged in")
    return payload["sub"]


# ============================================================================
# Catalogs (tones, languages, relationships): one source of truth for the dashboard
# ============================================================================

@APP_ROUTER.get("/App/tones")
@limiter.limit("60/min")
async def get_tones(request: Request):
    """Every tone the assistant can speak in, the languages, and the relationship types. Needs no login."""
    return {
        "tones": [{k: t[k] for k in ("id", "title", "icon", "group", "indian", "description")} for t in TONE_CATALOG],
        "languages": [{"id": k, "label": v} for k, v in LANGUAGE_LABELS.items()],
        "relationships": [
            {"id": c, "label": relationship_info(c)["detected_label"], "icon": relationship_info(c)["icon"],
             "description": relationship_info(c)["description"]}
            for c in RELATIONSHIP_CATEGORIES
        ],
    }


@APP_ROUTER.get("/App/relationship")
@limiter.limit("120/min")
async def get_relationship(request: Request, name: str = Query(default="", max_length=100)):
    """What the assistant would guess from a saved contact name (for the live hint while typing it)."""
    rel = detect_contact_relationship(name)
    return {"category": rel["category"], "label": rel["detected_label"], "icon": rel["icon"], "description": rel["description"]}


# ============================================================================
# Global Assistant Settings
# ============================================================================

@APP_ROUTER.post("/App/whatsapp_config")
@limiter.limit("30/min")
async def update_whatsapp_config(request: Request, configs: Configs_type):
    """Save global assistant behaviour: language, role, memory, rules, style, task."""
    email = _email_from_cookie(request)

    user = await get_user_by_email(email)
    if user is None:
        raise HTTPException(status_code=401, detail="Account not found")

    ok = await Save_WhatsappConfig(user_id=user.id, email=email, config=configs.model_dump())
    if not ok:
        raise HTTPException(status_code=500, detail="Could not save config")
    return {"status": "saved"}


@APP_ROUTER.get("/App/whatsapp_config")
@limiter.limit("60/min")
async def get_whatsapp_config(request: Request):
    """Load the saved global behaviour."""
    email = _email_from_cookie(request)
    config = await Read_WhatsappConfig(email)
    return {"configured": config is not None, "config": config}


# ============================================================================
# Contacts & Number of Chats / Custom Per-Contact Personas
# ============================================================================

@APP_ROUTER.get("/App/contacts")
@limiter.limit("60/min")
async def get_contacts(request: Request, query: str = Query(default="")):
    """
    Contacts for the logged-in user with chats, memory count, custom settings and how much was learned about
    how they write. Filters by phone number or contact name if `query` is supplied.
    """
    email = _email_from_cookie(request)
    contacts = await List_ContactsSummary(email)

    clean_q = query.strip().lower()
    if clean_q:
        contacts = [
            c for c in contacts
            if clean_q in c["whatsappNumber"].lower() or clean_q in (c.get("contactName") or "").lower()
        ]

    return {"contacts": contacts, "total": len(contacts)}


@APP_ROUTER.get("/App/contact_config")
@limiter.limit("60/min")
async def get_contact_config(request: Request, number: str = Query(...)):
    """Custom configuration for one number. hasCustomConfig=false means it uses the global defaults."""
    email = _email_from_cookie(request)
    cfg = await Read_ContactConfig(email, number)
    return {
        "whatsappNumber": number,
        "hasCustomConfig": cfg is not None and cfg.get("enabled", True),
        "config": cfg,
    }


@APP_ROUTER.post("/App/contact_config")
@limiter.limit("30/min")
async def update_contact_config(request: Request, payload: ContactConfigType):
    """Saves tone / relationship / learning settings (and optional task + notes) for one WhatsApp number."""
    email = _email_from_cookie(request)
    user = await get_user_by_email(email)
    if user is None:
        raise HTTPException(status_code=401, detail="Account not found")

    ok = await Save_ContactConfig(
        user_id=user.id,
        email=email,
        whatsapp_number=payload.whatsappNumber,
        config=payload.model_dump(exclude_unset=False),
    )
    if not ok:
        raise HTTPException(status_code=500, detail="Could not save contact configuration")
    return {"status": "saved", "whatsappNumber": payload.whatsappNumber}


@APP_ROUTER.delete("/App/contact_config")
@limiter.limit("30/min")
async def delete_contact_config(request: Request, number: str = Query(...)):
    """Removes custom overrides so the number uses the global settings. number='all' removes every override."""
    email = _email_from_cookie(request)
    if number.strip().lower() == "all":
        count = await Delete_AllContactConfigs(email)
        return {"status": "all_reverted_to_global", "deletedCount": count, "success": True}

    ok = await Delete_ContactConfig(email, number)
    return {"status": "reverted_to_global", "whatsappNumber": number, "success": ok}


@APP_ROUTER.get("/App/contact_configs")
@limiter.limit("60/min")
async def list_contact_configs(request: Request):
    """All custom contact configurations of this user."""
    email = _email_from_cookie(request)
    configs = await List_ContactConfigs(email)
    return {"configs": configs, "total": len(configs)}


@APP_ROUTER.delete("/App/contact_configs/all")
@limiter.limit("20/min")
async def delete_all_contact_configs(request: Request):
    """Removes all custom persona configurations, reverting every contact to the global settings."""
    email = _email_from_cookie(request)
    count = await Delete_AllContactConfigs(email)
    return {
        "status": "all_reverted_to_global",
        "deletedCount": count,
        "message": f"Successfully reverted {count} contacts to global settings.",
    }


@APP_ROUTER.post("/App/contact_name")
@limiter.limit("45/min")
async def sync_contact_name(request: Request, payload: ContactNameSyncType):
    """Sets a contact's display name and returns the relationship the assistant reads from it."""
    email = _email_from_cookie(request)
    ok = await Update_ContactName(email, payload.whatsappNumber, payload.contactName)
    if not ok:
        raise HTTPException(status_code=500, detail="Could not update contact name")

    rel = detect_contact_relationship(payload.contactName)
    return {
        "status": "synced",
        "whatsappNumber": payload.whatsappNumber,
        "contactName": payload.contactName,
        "relationship": rel["category"],
        "relationshipLabel": rel["detected_label"],
        "success": True,
    }


# ============================================================================
# Learned style ("self-learning replies")
# ============================================================================

@APP_ROUTER.get("/App/contact_style")
@limiter.limit("60/min")
async def get_contact_style(request: Request, number: str = Query(...)):
    """What the assistant has learned about how this contact writes (and how you write to them), plus the examples it holds."""
    email = _email_from_cookie(request)
    profile = await Read_StyleProfile(email, number)
    examples = await List_StyleExamples(email, number)
    summary = summarize_profile(profile) if profile else None
    return {
        "number": number,
        "learned": bool(profile and profile["n"] >= 3),
        "profile": summary,
        "examples": examples,
    }


@APP_ROUTER.delete("/App/contact_style")
@limiter.limit("20/min")
async def reset_contact_style(request: Request, number: str = Query(...)):
    """Forget everything learned about this contact (the profile and the auto-captured examples). Taught examples stay."""
    email = _email_from_cookie(request)
    return {"success": await Reset_StyleLearning(email, number)}


@APP_ROUTER.post("/App/style_examples")
@limiter.limit("30/min")
async def teach_style_example(request: Request, payload: StyleExampleType):
    """Teach a reply: 'when they say X, I answer Y'. Shown to the model as a few-shot example for this contact only."""
    email = _email_from_cookie(request)
    says = prepare_for_storage(payload.contactSays, max_chars=160, trusted=False)
    reply = prepare_for_storage(payload.youReply, max_chars=160, trusted=True)
    if not says.ok:
        raise HTTPException(status_code=422, detail=f"What the contact says can't be saved: {says.reason}.")
    if not reply.ok:
        raise HTTPException(status_code=422, detail=f"Your reply can't be saved: {reply.reason}.")

    added = await Save_StyleExamples(
        email, payload.whatsappNumber, [{"contactSays": says.text, "youReply": reply.text}], source="taught"
    )
    if not added:
        raise HTTPException(status_code=500, detail="Could not save the example")
    return {"status": "saved", "redacted": sorted(set(says.redactions + reply.redactions))}


@APP_ROUTER.delete("/App/style_examples")
@limiter.limit("30/min")
async def delete_style_example(request: Request, id: int = Query(..., ge=1)):
    email = _email_from_cookie(request)
    if not await Delete_StyleExample(id, email):
        raise HTTPException(status_code=404, detail="Example not found")
    return {"status": "deleted", "id": id}


@APP_ROUTER.post("/App/preview_reply")
@limiter.limit("12/min")
async def preview_reply(request: Request, payload: PreviewReplyType):
    """
    'Try it': builds the REAL prompt for this contact (tone, relationship, learned style, memories) and asks the LLM
    what it would answer to `message`. Tone / relationship / Indian-style given here override the saved ones for this
    preview only. Nothing is stored and nothing is sent on WhatsApp.
    """
    email = _email_from_cookie(request)
    number = payload.whatsappNumber.strip()

    config = await Read_WhatsappConfig(email) or DEFAULT_ASSISTANT_CONFIG
    saved = (await Read_ContactConfig(email, number)) if number else None
    contact_cfg = {**(saved or {}), "enabled": True}
    if payload.contactName:
        contact_cfg["contactName"] = payload.contactName
    for key in ("toneStyle", "relationship", "indianStyle"):
        value = getattr(payload, key)
        if value is not None:
            contact_cfg[key] = value

    profile = await Read_StyleProfile(email, number) if number else None
    examples = pick_examples(await List_StyleExamples(email, number), payload.message) if number else []

    memories: list[dict] = []
    if number:
        vec, source = await generate_embedding_ex(payload.message)
        memories = await Search_ChatMemories(
            email, number, vec, limit=5, query_text=payload.message, embedding_source=source
        )

    name = payload.contactName or (saved or {}).get("contactName") or None
    prompt = build_system_prompt(
        config,
        contact_name=name,
        contact_number=number or None,
        contact_config=contact_cfg,
        retrieved_memories=memories,
        style_profile=profile,
        style_examples=examples,
    )
    choices = explain_choices(config, name, number or None, contact_cfg, profile)

    result = {**choices, "reply": None, "llm": llm_ready(), "prompt": prompt, "promptChars": len(prompt), "error": None}
    if not llm_ready():
        result["error"] = "No LLM_API_KEY is set in Backend/.env, so there is no live reply. The briefing below is what the model would receive."
        return result
    try:
        reply = await generate_reply(build_messages(prompt, [], {"text": payload.message, "from_me": False}))
        result["reply"] = reply or None
        if not reply:
            result["error"] = "The model returned an empty reply."
    except LLMNotConfigured as e:
        result["error"] = str(e)
    except Exception as e:  # noqa: BLE001 - show the owner why, without leaking provider internals
        result["error"] = f"The LLM call failed ({type(e).__name__}). Check LLM_API_KEY / LLM_MODEL in Backend/.env."
    return result


# ============================================================================
# Long-term memory (pgvector) - safe by construction, see AI_AI_AI_AI_AI_AI/memory_safety.py
# ============================================================================

def _keyword_filter(memories: list[dict], query: str, limit: int) -> list[dict]:
    q = set(tokenize(query))
    scored = []
    for m in memories:
        overlap = len(q & set(tokenize(m.get("memoryText", ""))))
        if overlap:
            scored.append((overlap, m))
    return [{**m, "score": round(min(1.0, o / max(len(q), 1)), 3)} for o, m in sorted(scored, key=lambda x: -x[0])[:limit]]


@APP_ROUTER.get("/App/memories")
@limiter.limit("60/min")
async def get_memories(
    request: Request,
    number: str | None = Query(default=None),
    query: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    kind: str | None = Query(default=None),
):
    """
    Lists memories (pinned first, then newest) or searches them. With `query` and `number` the search uses the same
    ranking the assistant uses (meaning + keywords + importance + recency); with only `query` it is a keyword search
    across the account.
    """
    email = _email_from_cookie(request)
    q = (query or "").strip()
    n = (number or "").strip()

    if q and n:
        vec, source = await generate_embedding_ex(q)
        memories = await Search_ChatMemories(email, n, vec, limit=limit, query_text=q, embedding_source=source)
    elif q:
        memories = _keyword_filter(await List_ChatMemories(email, None, limit=300, kind=kind), q, limit)
    else:
        memories = await List_ChatMemories(email, n or None, limit=limit, kind=kind)

    return {"memories": memories, "count": len(memories)}


@APP_ROUTER.get("/App/memory_stats")
@limiter.limit("60/min")
async def get_memory_stats(request: Request):
    """Totals for the dashboard header, and which embedding engine new memories use right now."""
    email = _email_from_cookie(request)
    stats = await Memory_Stats(email)
    stats["engine"] = current_engine()
    return stats


@APP_ROUTER.post("/App/memories")
@limiter.limit("30/min")
async def add_memory(request: Request, payload: MemoryCreateType):
    """
    Adds a note for one contact (for example 'Prefers morning appointments'). It is cleaned, secrets such as OTPs,
    cards, Aadhaar or passwords are masked, and then it is stored with its embedding.
    """
    email = _email_from_cookie(request)
    decision = prepare_for_storage(payload.memoryText, max_chars=500, trusted=True)
    if not decision.ok:
        raise HTTPException(status_code=422, detail=f"This can't be remembered: {decision.reason}.")

    vec, source = await generate_embedding_ex(decision.text)
    outcome = await Save_MemoryItem(
        email,
        payload.whatsappNumber,
        text=decision.text,
        embedding=vec,
        embedding_source=source,
        kind="note",
        importance=0.8,
        pinned=payload.pinned,
        source="owner",
    )
    if outcome == "failed":
        raise HTTPException(status_code=500, detail="Could not store the memory")
    return {"status": "saved", "result": outcome, "memoryText": decision.text, "redacted": decision.redactions}


@APP_ROUTER.patch("/App/memories/{memory_id}")
@limiter.limit("60/min")
async def update_memory(request: Request, memory_id: int, payload: MemoryUpdateType):
    """Pin / unpin a memory, or correct its text (it is screened again and re-embedded)."""
    email = _email_from_cookie(request)
    text = embedding = source = None
    if payload.memoryText is not None:
        decision = prepare_for_storage(payload.memoryText, max_chars=500, trusted=True)
        if not decision.ok:
            raise HTTPException(status_code=422, detail=f"This can't be remembered: {decision.reason}.")
        text = decision.text
        embedding, source = await generate_embedding_ex(text)

    ok = await Update_ChatMemory(memory_id, email, pinned=payload.pinned, text=text, embedding=embedding, embedding_source=source)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"status": "updated", "id": memory_id}


@APP_ROUTER.delete("/App/memories/{memory_id}")
@limiter.limit("30/min")
async def delete_memory(request: Request, memory_id: int):
    """Deletes one memory of this account."""
    email = _email_from_cookie(request)
    if not await Delete_ChatMemory(memory_id=memory_id, email=email):
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"status": "deleted", "id": memory_id}


@APP_ROUTER.delete("/App/contact_memories")
@limiter.limit("10/min")
async def delete_contact_memories(request: Request, number: str = Query(..., min_length=3), kind: str | None = Query(default=None)):
    """'Forget this contact': deletes all their memories, or only one kind (kind=turn removes the old raw chat turns)."""
    email = _email_from_cookie(request)
    deleted = await Delete_ContactMemories(email, number, kind)
    return {"status": "deleted", "deletedCount": deleted}


# ============================================================================
# Automation Suite Overview Endpoint
# ============================================================================

@APP_ROUTER.get("/App/automations")
@limiter.limit("60/min")
async def get_automations_overview(request: Request):
    """Platform numbers for the dashboard: contacts, custom personas, learned styles and memories."""
    email = _email_from_cookie(request)
    contacts = await List_ContactsSummary(email)
    stats = await Memory_Stats(email)

    return {
        "platform": "Web-Vector Automation Core",
        "channels": [
            {"id": "whatsapp", "name": "WhatsApp Engine", "status": "active", "type": "chat_automation"},
            {"id": "pgvector", "name": "Semantic Memory", "status": "active", "type": "memory_engine"},
        ],
        "stats": {
            "totalContacts": len(contacts),
            "customPersonas": sum(1 for c in contacts if c.get("hasCustomConfig")),
            "learnedStyles": sum(1 for c in contacts if c.get("learnedMessages", 0) >= 3),
            "totalInteractions": sum(c.get("chatCount", 0) for c in contacts),
            "memories": stats["total"],
            "vectorMemoryActive": True,
        },
    }

"""
test_memory_db.py - the memory and learned-style storage, against the REAL Postgres + pgvector (like the other DB tests).
Every test works on a throw-away account and removes its rows afterwards.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.embeddings import LOCAL_SOURCE, fallback_embedding
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.style_learning import learn_from_event
from FastAPI_WebAuth.Common_configs import DATABASE_URL
from FastAPI_WebAuth.db import App
from FastAPI_WebAuth.db.App import (
    Delete_ChatMemory,
    Delete_ContactMemories,
    Delete_StyleExample,
    List_ChatMemories,
    List_ContactsSummary,
    List_StyleExamples,
    Memory_Stats,
    Read_StyleProfile,
    Record_ContactMessage,
    Reset_StyleLearning,
    Save_MemoryItem,
    Save_StyleExamples,
    Save_StyleProfile,
    Search_ChatMemories,
    Update_ChatMemory,
)
from FastAPI_WebAuth.db.web_db import engine

NUMBER = "919876543210"
OTHER_NUMBER = "919000000001"


@pytest.fixture
async def acct(user):
    """The throw-away account from conftest, plus cleanup of the memory / style rows keyed by its email."""
    email = user["email"]
    yield email
    async with engine.begin() as conn:
        for table in ("memory", "contact_style_profiles", "style_examples", "contact_chat_stats", "contact_configs"):
            await conn.execute(text(f"DELETE FROM {table} WHERE email = :e"), {"e": email})


async def put(email, content, number=NUMBER, **kw):
    return await Save_MemoryItem(
        email, number, text=content, embedding=fallback_embedding(content), embedding_source=LOCAL_SOURCE, **kw
    )


async def search(email, query, number=NUMBER, **kw):
    return await Search_ChatMemories(
        email, number, fallback_embedding(query), query_text=query, embedding_source=LOCAL_SOURCE, **kw
    )


# ---------------------------------------------------------------- saving

async def test_the_same_thing_said_again_is_refreshed_not_duplicated(acct):
    assert await put(acct, "Likes cricket.", kind="fact") == "inserted"
    assert await put(acct, "Likes cricket.", kind="fact") == "refreshed"
    rows = await List_ChatMemories(acct, NUMBER)
    assert len(rows) == 1 and rows[0]["hits"] == 1


async def test_a_near_duplicate_is_merged_without_needing_a_key(acct):
    await put(acct, "Likes cricket.")
    assert await put(acct, "likes CRICKET") in ("updated", "refreshed")
    assert len(await List_ChatMemories(acct, NUMBER)) == 1


async def test_different_things_stay_separate(acct):
    await put(acct, "Likes cricket.")
    await put(acct, "Allergic to peanuts.")
    assert len(await List_ChatMemories(acct, NUMBER)) == 2


async def test_a_newer_fact_replaces_an_older_one_with_the_same_key(acct):
    assert await put(acct, "Lives in Pune.", key="location") == "inserted"
    assert await put(acct, "Lives in Mumbai.", key="location") == "updated"
    rows = await List_ChatMemories(acct, NUMBER)
    assert [r["memoryText"] for r in rows] == ["Lives in Mumbai."]


async def test_a_pinned_fact_stays_pinned_when_the_same_key_is_seen_again_unpinned(acct):
    await put(acct, "Name is Priya.", key="name", pinned=True, importance=0.9)
    await put(acct, "Name is Priya.", key="name")
    (row,) = await List_ChatMemories(acct, NUMBER)
    assert row["pinned"] is True and row["importance"] >= 0.9


async def test_memories_are_kept_per_contact_and_per_account(acct):
    await put(acct, "Likes cricket.")
    await put(acct, "Likes football.", number=OTHER_NUMBER)
    assert [r["memoryText"] for r in await List_ChatMemories(acct, NUMBER)] == ["Likes cricket."]
    assert await List_ChatMemories("someone-else@example.com", NUMBER) == []
    assert len(await List_ChatMemories(acct, None)) == 2


# ---------------------------------------------------------------- pruning and expiry

async def test_pruning_drops_the_least_important_but_never_pinned_or_owner_notes(acct, monkeypatch):
    monkeypatch.setattr(App, "MEMORY_MAX_PER_CONTACT", 4)
    await put(acct, "Name is Priya.", key="name", pinned=True, importance=0.95)
    await put(acct, "Pay the electricity bill every month", kind="note", source="owner", importance=0.3)
    regular = [
        ("Favourite colour is green", 0.3),
        ("Plays the guitar on weekends", 0.4),
        ("Has a dog named Bruno", 0.7),
        ("Studied at IIT Bombay", 0.8),
    ]
    for content, importance in regular:
        await put(acct, content, importance=importance)

    remaining = {r["memoryText"] for r in await List_ChatMemories(acct, NUMBER)}
    assert len(remaining) == 4
    assert {"Name is Priya.", "Pay the electricity bill every month"} <= remaining
    assert {"Has a dog named Bruno", "Studied at IIT Bombay"} <= remaining
    assert "Favourite colour is green" not in remaining


async def test_expired_items_are_not_found_and_are_cleaned_up_on_the_next_write(acct):
    await put(acct, "Asked to be reminded: call the bank.", kind="commitment", ttl_days=1)
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE memory SET expires_at = :t WHERE email = :e"),
            {"t": datetime.now(timezone.utc) - timedelta(hours=1), "e": acct},
        )
    assert await search(acct, "call the bank") == []
    await put(acct, "Likes cricket.")  # any write prunes what expired
    assert [r["memoryText"] for r in await List_ChatMemories(acct, NUMBER)] == ["Likes cricket."]


# ---------------------------------------------------------------- searching

async def test_search_returns_what_is_relevant_for_this_contact_only(acct):
    await put(acct, "Diet: vegetarian.", key="diet", importance=0.8, pinned=True)
    await put(acct, "Lives in Pune.", key="location", importance=0.6)
    await put(acct, "Supports Chelsea.", number=OTHER_NUMBER)

    food = [m["memoryText"] for m in await search(acct, "what should we order for dinner?")]
    assert "Diet: vegetarian." in food and "Lives in Pune." not in food and "Supports Chelsea." not in food
    city = [m["memoryText"] for m in await search(acct, "which city do you live in")]
    assert "Lives in Pune." in city
    assert await search("someone-else@example.com", "dinner") == []


async def test_search_ignores_old_raw_turns(acct):
    await put(acct, "Contact: dinner? | Assistant: veg thali", kind="turn")
    assert await search(acct, "dinner veg thali") == []


async def test_vectors_made_by_another_engine_are_not_compared(acct):
    other = await Save_MemoryItem(
        acct, NUMBER, text="Likes spicy food", embedding=fallback_embedding("zzz qqq"), embedding_source="remote:another-model"
    )
    assert other == "inserted"
    # Found by its words, not by the unrelated vector.
    assert [m["memoryText"] for m in await search(acct, "any spicy food today")] == ["Likes spicy food"]


async def test_using_a_memory_counts_a_hit(acct):
    await put(acct, "Likes cricket.", importance=0.6)
    assert await search(acct, "cricket match today", touch=True)
    (row,) = await List_ChatMemories(acct, NUMBER)
    assert row["hits"] >= 1


# ---------------------------------------------------------------- editing and forgetting

async def test_update_and_delete_only_touch_your_own_memories(acct):
    await put(acct, "Likes cricket.")
    (row,) = await List_ChatMemories(acct, NUMBER)

    assert await Update_ChatMemory(row["id"], acct, pinned=True)
    assert not await Update_ChatMemory(row["id"], "someone-else@example.com", pinned=False)
    assert not await Update_ChatMemory(999_999_999, acct, pinned=True)
    assert not await Update_ChatMemory(row["id"], acct)  # nothing to change

    assert not await Delete_ChatMemory(row["id"], "someone-else@example.com")
    assert not await Delete_ChatMemory(999_999_999, acct)
    assert await Delete_ChatMemory(row["id"], acct)
    assert await List_ChatMemories(acct, NUMBER) == []


async def test_editing_the_text_re_embeds_it_and_marks_it_as_the_owners(acct):
    await put(acct, "Lives in Pune.")
    (row,) = await List_ChatMemories(acct, NUMBER)
    new_text = "Lives in Nagpur."
    assert await Update_ChatMemory(row["id"], acct, text=new_text, embedding=fallback_embedding(new_text), embedding_source=LOCAL_SOURCE)
    (edited,) = await List_ChatMemories(acct, NUMBER)
    assert edited["memoryText"] == new_text and edited["source"] == "owner"
    assert [m["memoryText"] for m in await search(acct, "which city do you live in")] == [new_text]


async def test_forget_a_contact_or_just_their_old_raw_turns(acct):
    await put(acct, "Contact: hi | Assistant: hello", kind="turn")
    await put(acct, "Likes cricket.")
    assert await Delete_ContactMemories(acct, NUMBER, "turn") == 1
    assert [r["memoryText"] for r in await List_ChatMemories(acct, NUMBER)] == ["Likes cricket."]
    assert await Delete_ContactMemories(acct, NUMBER) == 1
    assert await List_ChatMemories(acct, NUMBER) == []


async def test_stats_for_the_dashboard(acct):
    await put(acct, "Name is Priya.", key="name", pinned=True, importance=0.9)
    await put(acct, "Contact: hi | Assistant: hello", kind="turn")
    stats = await Memory_Stats(acct)
    assert stats["total"] == 2 and stats["pinned"] == 1 and stats["legacyTurns"] == 1 and stats["contacts"] == 1
    assert stats["byKind"]["turn"] == 1


# ---------------------------------------------------------------- learned style

def _profile():
    return learn_from_event(None, [{"id": str(i), "text": t, "from_me": False} for i, t in enumerate(["bhai kya haal", "arre yaar", "chal bro"])])


async def test_style_profile_round_trip_and_update(acct):
    assert await Read_StyleProfile(acct, NUMBER) is None
    p = _profile()
    assert await Save_StyleProfile(acct, NUMBER, p)
    assert (await Read_StyleProfile(acct, NUMBER))["n"] == 3
    p["n"] = 7
    assert await Save_StyleProfile(acct, NUMBER, p)  # saving again updates instead of failing on the unique key
    assert (await Read_StyleProfile(acct, NUMBER))["n"] == 7
    assert await Read_StyleProfile(acct, OTHER_NUMBER) is None


async def test_the_same_exchange_is_stored_once_and_old_ones_are_trimmed(acct):
    ex = {"messageId": "m1", "contactSays": "kya haal", "youReply": "badhiya"}
    assert await Save_StyleExamples(acct, NUMBER, [ex], "auto") == 1
    assert await Save_StyleExamples(acct, NUMBER, [ex], "auto") == 0  # the bridge re-sends history; no duplicates
    many = [{"messageId": f"x{i}", "contactSays": f"msg {i}", "youReply": f"reply {i}"} for i in range(App.MAX_AUTO_EXAMPLES + 10)]
    await Save_StyleExamples(acct, NUMBER, many, "auto")
    kept = [e for e in await List_StyleExamples(acct, NUMBER, limit=200) if e["source"] == "auto"]
    assert len(kept) == App.MAX_AUTO_EXAMPLES
    assert any(e["youReply"] == f"reply {App.MAX_AUTO_EXAMPLES + 9}" for e in kept)  # the newest survive


async def test_resetting_what_was_learned_keeps_what_the_owner_taught(acct):
    await Save_StyleProfile(acct, NUMBER, _profile())
    await Save_StyleExamples(acct, NUMBER, [{"messageId": "m1", "contactSays": "a", "youReply": "b"}], "auto")
    await Save_StyleExamples(acct, NUMBER, [{"contactSays": "kaise ho", "youReply": "ekdum mast"}], "taught")

    assert await Reset_StyleLearning(acct, NUMBER)
    assert await Read_StyleProfile(acct, NUMBER) is None
    left = await List_StyleExamples(acct, NUMBER)
    assert [(e["source"], e["youReply"]) for e in left] == [("taught", "ekdum mast")]


async def test_deleting_an_example_is_limited_to_your_own(acct):
    await Save_StyleExamples(acct, NUMBER, [{"contactSays": "kaise ho", "youReply": "mast"}], "taught")
    (ex,) = await List_StyleExamples(acct, NUMBER)
    assert not await Delete_StyleExample(ex["id"], "someone-else@example.com")
    assert await Delete_StyleExample(ex["id"], acct)
    assert not await Delete_StyleExample(ex["id"], acct)


async def test_the_contact_list_shows_what_was_learned(acct):
    await Record_ContactMessage(email=acct, whatsapp_number=NUMBER, contact_name="Mummy ❤️", message_text="beta khana khaya?")
    await Save_StyleProfile(acct, NUMBER, _profile())
    (c,) = [c for c in await List_ContactsSummary(acct) if c["whatsappNumber"] == NUMBER]
    assert c["learnedMessages"] == 3 and c["learnStyle"] is True
    assert c["relationship"] == "family" and c["relationshipAuto"] is True and c["indian"] is True


# ---------------------------------------------------------------- upgrading a database made by an older version

async def test_an_old_memory_table_is_upgraded_and_its_rows_become_legacy_turns():
    schema = f"wv_mig_{uuid.uuid4().hex[:8]}"
    scratch = create_async_engine(DATABASE_URL, connect_args={"server_settings": {"search_path": f"{schema}, public"}})
    try:
        async with engine.begin() as conn:
            await conn.execute(text(f"CREATE SCHEMA {schema}"))
        async with scratch.begin() as conn:
            await conn.execute(text(
                'CREATE TABLE memory (id SERIAL PRIMARY KEY, "chatId" VARCHAR(100), sender_text TEXT, '
                "contact_text TEXT, embedding vector(768) NOT NULL, created_at TIMESTAMPTZ DEFAULT now())"
            ))
            await conn.execute(
                text('INSERT INTO memory ("chatId", sender_text, contact_text, embedding) VALUES (\'chat\', \'hi\', \'hello\', :v)'),
                {"v": "[" + ",".join(["0.1"] * 768) + "]"},
            )

        await App.reconcile_all_tables(scratch)
        await App.reconcile_all_tables(scratch)  # running it twice is harmless

        async with scratch.connect() as conn:
            row = (await conn.execute(text("SELECT kind, source, importance, pinned, hits, email FROM memory"))).one()
            columns = {c for (c,) in (await conn.execute(text(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = :s AND table_name = 'memory'"
            ), {"s": schema})).all()}
        assert tuple(row) == ("turn", "legacy", 0.3, False, 0, "")
        assert {"kind", "fact_key", "importance", "pinned", "hits", "source", "embedding_source", "last_seen_at", "expires_at"} <= columns
    finally:
        await scratch.dispose()
        async with engine.begin() as conn:
            await conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))

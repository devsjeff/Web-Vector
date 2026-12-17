"""
whatsapp_kafka.py - the Python worker: Kafka consumer + producer + LLM.

Run from the Backend/ folder:

    python -m FastAPI_WebAuth.Kafka.whatsapp_kafka

Flow:
  1. read IncomingEvent from topic  whatsapp.incoming
  2. load user settings from Postgres
  3. build prompt, ask the LLM
  4. write OutgoingEvent to topic   whatsapp.outgoing
  5. commit the Kafka offset (only AFTER step 4)
"""
import asyncio
import json
import signal
import time
import uuid

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from pydantic import ValidationError

from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.embeddings import generate_embedding_ex
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.memory_engine import facts_from_message
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.prompt_builder import DEFAULT_ASSISTANT_CONFIG, build_messages, build_system_prompt
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.style_learning import (
    capture_examples,
    learn_from_event,
    pick_examples,
    remember_bot_reply,
)
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.WhatsappAi import LLMNotConfigured, generate_reply
from FastAPI_WebAuth.Common_configs import (
    EVENT_MAX_AGE_SECONDS,
    KAFKA_BROKERS,
    KAFKA_TOPIC_INCOMING,
    KAFKA_TOPIC_OUTGOING,
    KAFKA_WORKER_GROUP_ID,
    MEMORY_EPISODE_TTL_DAYS,
    MEMORY_EPISODES,
    MEMORY_TOP_K,
    STYLE_LEARNING,
)
from FastAPI_WebAuth.db.App import (
    List_StyleExamples,
    Read_ContactConfig,
    Read_StyleProfile,
    Read_WhatsappConfig,
    Record_ContactMessage,
    Save_MemoryItem,
    Save_StyleExamples,
    Save_StyleProfile,
    Search_ChatMemories,
)
from FastAPI_WebAuth.db.web_db import get_user_by_email
from FastAPI_WebAuth.Kafka.events import IncomingEvent, OutgoingEvent

RETRY_BASE_SECONDS = 2
RETRY_MAX_SECONDS = 30

_warned_no_llm = False


def _history_items(event: IncomingEvent) -> list[dict]:
    """The shape style_learning works with. `by_bot` is True for replies our own assistant sent."""
    return [
        {"id": m.message_id, "text": m.text, "from_me": m.from_me, "by_bot": m.bot}
        for m in event.history
    ]


async def _learn_contact_facts(event: IncomingEvent) -> None:
    """
    Semantic memory: keep what the CONTACT said about themselves ("I'm vegetarian", "my birthday is 12 March").
    Only template-extracted, secret-redacted, injection-screened facts are stored, never raw chat text and never the
    assistant's own replies. See AI_AI_AI_AI_AI_AI/memory_engine.py and memory_safety.py.
    """
    number = event.chat_with_number
    if not number or not event.message.text:
        return
    facts = facts_from_message(
        event.message.text, episodes=MEMORY_EPISODES, episode_ttl_days=MEMORY_EPISODE_TTL_DAYS
    )
    for fact in facts:
        vec, source = await generate_embedding_ex(fact.text)
        await Save_MemoryItem(
            event.email,
            number,
            text=fact.text,
            embedding=vec,
            embedding_source=source,
            kind=fact.kind,
            key=fact.key,
            importance=fact.importance,
            pinned=fact.pinned,
            ttl_days=fact.ttl_days,
            source="contact",
            chat_id=event.chat_jid,
        )
    if facts:
        print(f"[worker] memory: kept {len(facts)} item(s) about {number}")


async def process_event(event: IncomingEvent) -> OutgoingEvent | None:
    age_seconds = time.time() - event.created_at / 1000
    if age_seconds > EVENT_MAX_AGE_SECONDS:
        print(f"[worker] skip {event.event_id}: too old ({int(age_seconds)}s)")
        return None

    if event.chat_with_number and event.whatsapp_number and event.chat_with_number == event.whatsapp_number:
        return None

    # Track conversation count and last activity for this contact number
    if event.chat_with_number:
        try:
            await Record_ContactMessage(
                email=event.email,
                whatsapp_number=event.chat_with_number,
                contact_name=event.contact_name,
                message_text=event.message.text,
            )
        except Exception as e:
            print(f"[worker] stat record error: {e}")

    # Check for per-contact custom configuration (unique style, sarcastic tone, custom instructions)
    contact_config = None
    if event.chat_with_number:
        try:
            contact_config = await Read_ContactConfig(event.email, event.chat_with_number)
        except Exception as e:
            print(f"[worker] contact config read error: {e}")

    # Global assistant settings fallback
    config = await Read_WhatsappConfig(event.email)
    if config is None:
        if await get_user_by_email(event.email) is None:
            print(f"[worker] skip {event.event_id}: no account found for {event.email}")
            return None
        config = DEFAULT_ASSISTANT_CONFIG
        print(f"[worker] {event.email} has no saved settings; using safe default assistant behavior")

    number = event.chat_with_number
    # The per-contact switch is honoured even when the contact's other overrides are turned off.
    learn_style = bool(
        STYLE_LEARNING and number and (contact_config is None or contact_config.get("learnStyle", True))
    )
    history_items = _history_items(event)

    # Self-learning: how this contact writes, and how the owner answers them. Every message is learned once.
    style_profile = None
    style_examples: list[dict] = []
    if learn_style:
        try:
            current_item = {"id": event.message.message_id, "text": event.message.text, "from_me": False, "by_bot": False}
            style_profile = learn_from_event(await Read_StyleProfile(event.email, number), history_items, current_item)
            await Save_StyleProfile(event.email, number, style_profile)

            captured = capture_examples(history_items, style_profile.get("bot_hashes"))
            if captured:
                await Save_StyleExamples(event.email, number, captured, source="auto")
            style_examples = pick_examples(await List_StyleExamples(event.email, number), event.message.text)
        except Exception as e:
            print(f"[worker] style learning error: {e}")

    # Semantic memory retrieval: meaning + keywords + importance + recency, pinned core facts always included
    retrieved_memories = []
    if number and event.message.text:
        try:
            query_vec, query_source = await generate_embedding_ex(event.message.text)
            retrieved_memories = await Search_ChatMemories(
                event.email,
                number,
                query_vec,
                limit=MEMORY_TOP_K,
                query_text=event.message.text,
                embedding_source=query_source,
                touch=True,
            )
        except Exception as e:
            print(f"[worker] memory search error: {e}")

    system_prompt = build_system_prompt(
        config,
        contact_name=event.contact_name,
        contact_number=number,
        owner_number=event.whatsapp_number,
        contact_config=contact_config,
        retrieved_memories=retrieved_memories,
        style_profile=style_profile,
        style_examples=style_examples,
    )
    history = [{"text": m.text, "from_me": m.from_me} for m in event.history]
    current = {"text": event.message.text, "from_me": False}
    messages = build_messages(system_prompt, history, current)

    global _warned_no_llm
    reply = None
    llm_missing = False
    try:
        reply = await generate_reply(messages)
    except LLMNotConfigured as e:
        # Not an outage: nothing to retry. Say it once, loudly, and keep the partition moving.
        llm_missing = True
        if not _warned_no_llm:
            print(f"[worker] {e}")
            _warned_no_llm = True
        print(f"[worker] skip {event.event_id}: no LLM configured (the contact's message is still remembered)")

    # Remember what the contact told us about themselves, even if no reply could be written.
    try:
        await _learn_contact_facts(event)
    except Exception as e:
        print(f"[worker] memory save error: {e}")

    if not reply:
        if not llm_missing:
            print(f"[worker] skip {event.event_id}: the LLM returned an empty reply")
        return None

    # Note our own reply so it is never mistaken for the owner's voice when the bridge re-sends history later
    if learn_style and style_profile is not None:
        try:
            await Save_StyleProfile(event.email, number, remember_bot_reply(style_profile, reply))
        except Exception as e:
            print(f"[worker] style profile save error: {e}")

    return OutgoingEvent(
        event_id=str(uuid.uuid4()),
        created_at=int(time.time() * 1000),
        email=event.email,
        chat_jid=event.chat_jid,
        chat_with_number=event.chat_with_number,
        reply=reply,
        in_reply_to=event.message.message_id,
    )



async def ensure_topics() -> None:
    admin = AIOKafkaAdminClient(bootstrap_servers=KAFKA_BROKERS)
    await admin.start()
    try:
        existing = set(await admin.list_topics())
        missing = [t for t in (KAFKA_TOPIC_INCOMING, KAFKA_TOPIC_OUTGOING) if t not in existing]
        if missing:
            await admin.create_topics([NewTopic(name=t, num_partitions=1, replication_factor=1) for t in missing])
            print(f"[worker] created topics: {missing}")
    finally:
        await admin.close()


async def _retry_start(label: str, start, attempts: int = 30) -> None:
    for attempt in range(1, attempts + 1):
        try:
            await start()
            return
        except Exception as e:
            print(f"[worker] {label} not ready ({attempt}/{attempts}): {e}")
            await asyncio.sleep(2)
    raise RuntimeError(f"{label}: could not connect to Kafka at {KAFKA_BROKERS}")


async def _handle_one(msg, producer: AIOKafkaProducer) -> None:
    raw = msg.value
    if raw is None:
        print(f"[worker] empty message at offset {msg.offset}, skipped")
        return

    try:
        payload = json.loads(raw)
    except Exception as e:
        print(f"[worker] non-JSON message at offset {msg.offset}, skipped: {e}")
        return

    try:
        event = IncomingEvent.model_validate(payload)
    except ValidationError as e:
        details = "; ".join(
            f"{'.'.join(str(x) for x in err.get('loc', ()))}: {err.get('msg')}" for err in e.errors()[:5]
        )
        print(f"[worker] pydantic validation failed at offset {msg.offset}: {details}")
        return
    except Exception as e:
        print(f"[worker] bad message at offset {msg.offset}, skipped: {e}")
        return

    text_preview = (event.message.text or "")[:80]
    print(f"[worker] in : {event.email} <- {event.chat_with_number}: {text_preview!r}")
    outgoing = await process_event(event)

    if outgoing is None:
        return

    body = outgoing.model_dump(by_alias=True, mode="json")
    encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
    await producer.send_and_wait(KAFKA_TOPIC_OUTGOING, value=encoded, key=msg.key)
    print(f"[worker] out: {outgoing.email} -> {outgoing.chat_with_number}: {outgoing.reply[:80]!r}")


async def run_worker() -> None:
    # Ensure database tables, pgvector extension, and column migrations are ready
    try:
        from FastAPI_WebAuth.db.web_db import init_db
        await init_db()
        print("[worker] Database schema verified and ready")
    except Exception as e:
        print(f"[worker] Database init warning: {e}")

    await _retry_start("topics", ensure_topics)

    consumer = AIOKafkaConsumer(
        KAFKA_TOPIC_INCOMING,
        bootstrap_servers=KAFKA_BROKERS,
        group_id=KAFKA_WORKER_GROUP_ID,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=None,
    )
    producer = AIOKafkaProducer(bootstrap_servers=KAFKA_BROKERS, acks="all")

    await _retry_start("consumer", consumer.start)
    await _retry_start("producer", producer.start)

    stop = asyncio.Event()
    try:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop.set)
    except NotImplementedError:
        pass

    print(f"[worker] ready - reading '{KAFKA_TOPIC_INCOMING}', writing '{KAFKA_TOPIC_OUTGOING}' (Kafka {KAFKA_BROKERS})")

    retry_attempts: dict[tuple, int] = {}
    try:
        while not stop.is_set():
            batches = await consumer.getmany(timeout_ms=1000, max_records=1)
            for topic_partition, messages in batches.items():
                for msg in messages:
                    message_key = (topic_partition, msg.offset)
                    try:
                        await _handle_one(msg, producer)
                    except Exception as error:
                        attempt = retry_attempts.get(message_key, 0) + 1
                        retry_attempts[message_key] = attempt
                        delay = min(RETRY_BASE_SECONDS * 2 ** min(attempt - 1, 4), RETRY_MAX_SECONDS)
                        print(
                            f"[worker] retrying offset {msg.offset} in {delay}s after "
                            f"{type(error).__name__}: {error}"
                        )
                        consumer.seek(topic_partition, msg.offset)
                        await asyncio.sleep(delay)
                        break

                    await consumer.commit()
                    retry_attempts.pop(message_key, None)
    finally:
        print("[worker] stopping ...")
        await consumer.stop()
        await producer.stop()


if __name__ == "__main__":
    try:
        asyncio.run(run_worker())
    except KeyboardInterrupt:
        pass

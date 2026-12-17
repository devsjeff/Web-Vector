"""
memory_engine.py - decides WHAT is worth remembering about a contact, and WHICH memories to bring back.

Old behaviour: after every reply the whole turn ("Contact: ... | Assistant: ...") was saved forever and the 4 nearest
turns were pasted into the system prompt. That stored the assistant's own guesses as "facts", never forgot anything,
and let any contact write text that came back later inside the trusted part of the prompt.

New behaviour:

  1. FACTS   Short, normalised sentences the contact states about THEMSELVES ("Name is Rahul.", "Lives in Pune.",
             "Allergic to penicillin.", "Birthday is 14 March."). They come from fixed patterns (English, Hinglish,
             a little Devanagari), so the stored text is OUR sentence, not the contact's raw words - a contact cannot
             smuggle instructions through a fact. Facts with a key (name, location, diet, birthday ...) are REPLACED
             when the contact says something newer, so memory is corrected instead of piling up contradictions.
  2. EPISODES  Optional short quote of something the contact said, redacted and screened, kept 45 days (not forever).
  3. The assistant's own replies are never stored.
  4. RANKING  semantic similarity (only between vectors of the SAME engine) + keyword overlap + importance + recency,
             always including the few pinned core facts (name, allergies, birthday).

Everything here is a pure function (no database, no network) so it is fast to test.
"""
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone

from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.embeddings import cosine_similarity, tokenize
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.memory_safety import (
    clean_text,
    looks_like_injection,
    prepare_for_storage,
    redact_sensitive,
)

MAX_FACTS_PER_MESSAGE = 6

# ---------------------------------------------------------------- data


@dataclass(frozen=True)
class Fact:
    kind: str  # identity | location | work | preference | relation | event | schedule | health | commitment | episode
    key: str | None  # same key -> the newer fact REPLACES the older one
    text: str
    importance: float
    pinned: bool = False
    ttl_days: int | None = None


# ---------------------------------------------------------------- slot cleaning

_REJECT_SLOTS = frozenset(
    "it this that you me him her them us what something anything nothing everything everyone someone one".split()
)
_BAD_FIRST_WORDS = frozenset("it this that how when what you him her them us me being if where who why the a an my your".split())
_EPHEMERAL = frozenset({"now", "today", "tonight", "right now", "tomorrow", "currently", "rn", "later", "soon"})
_NAME_STOP = frozenset(
    "not here fine good sorry busy tired happy sad sure ok okay also just the a an and but there from in at on to is".split()
)
_TIMEISH = re.compile(
    r"\d|\b(?:mon|tue|wed|thu|fri|sat|sun|morning|evening|night|noon|afternoon|weekend|weekday|subah|shaam|raat)", re.I
)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def _slot(raw: str | None, max_len: int = 50, allow_leading_article: bool = False, min_len: int = 2) -> str | None:
    """Keeps only plain words / digits / a few punctuation marks. Returns None when the slot is empty or unsafe."""
    if not raw:
        return None
    s = "".join(
        ch for ch in raw
        if ch.isalnum() or unicodedata.category(ch).startswith("M") or ch in " '’&/.,:+₹-"
    )
    s = re.sub(r"\s+", " ", s).strip(" .,:;-'’")
    if len(s) < min_len or len(s) > max_len or len(s.split()) > 6:
        return None
    low = s.lower()
    if "redacted" in low:
        return None
    if low in _REJECT_SLOTS or low in _EPHEMERAL or "http" in low or "www." in low:
        return None
    first = low.split()[0]
    if first in _BAD_FIRST_WORDS and not (allow_leading_article and first in ("the", "a", "an", "my")):
        return None
    if looks_like_injection(s):
        return None
    return s


def _name(first: str | None, second: str | None = None) -> str | None:
    parts = [p for p in (first, second) if p]
    if not parts or parts[0].lower() in _NAME_STOP:
        return None
    cleaned = " ".join(re.sub(r"[^A-Za-z'’\-]", "", p).capitalize() for p in parts)
    return cleaned if 2 <= len(cleaned) <= 32 and not looks_like_injection(cleaned) else None


def _valid_date(s: str) -> bool:
    words = re.findall(r"[A-Za-z]{3,9}", s)
    if words and not any(w.lower()[:3] in _MONTHS for w in words):
        return False
    return len(s) <= 24


# ---------------------------------------------------------------- the patterns

_END = r"(?=\s*[.,!?;\n]|\s*$|\s+(?:and|but|because|since|so|now|though|lekin|par|aur|kyunki|isliye)\b)"
_X = r"([A-Za-z\u0900-\u097F][^.,!?;\n]{1,48}?)"
_NAME_WORD = r"([A-Za-z][A-Za-z'’\-]{1,20})(?:\s+([A-Z][A-Za-z'’\-]{1,20}))?"
_DATE = (
    r"((?:\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?[A-Za-z]{3,9}(?:\s+\d{4})?)"
    r"|(?:[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?)"
    r"|(?:\d{1,2}[/\-.]\d{1,2}(?:[/\-.]\d{2,4})?))"
)
_OCCUPATIONS = (
    "engineer|doctor|teacher|student|developer|designer|lawyer|accountant|manager|nurse|writer|artist|entrepreneur|"
    "freelancer|consultant|professor|architect|chef|driver|farmer|businessman|businesswoman|shopkeeper|pilot|analyst|ca"
)
_RELATIONS_EN = (
    "wife|husband|mom|mother|dad|father|brother|sister|son|daughter|girlfriend|boyfriend|fiancee?|best\\s+friend|boss|"
    "colleague|roommate|partner"
)
_RELATIONS_HI = "behen|bahen|bhabhi|beti|patni|bivi|mummy|maa|papa|bhai|beta|wife|husband|girlfriend|boyfriend|dost"

I = re.I


# Each rule: (compiled pattern, builder(match) -> Fact | None). Builders get the match of ONE sentence.
def _rules() -> list[tuple[re.Pattern, "callable"]]:
    r: list[tuple[re.Pattern, "callable"]] = []

    def add(pattern: str, builder, flags: int = 0):
        r.append((re.compile(pattern, flags), builder))

    # ---- identity
    def name_fact(m):
        n = _name(m.group(1), m.group(2) if m.lastindex and m.lastindex >= 2 else None)
        return Fact("identity", "name", f"Name is {n}.", 0.9, pinned=True) if n else None

    add(r"(?i:\bmy\s+name(?:['’]s|\s+is)|\bi\s+go\s+by)\s+" + _NAME_WORD + r"\b", name_fact)
    add(r"(?i:\bmer[ai]\s+(?:naam|nam))\s+" + _NAME_WORD + r"\s+(?i:hai|h|he)\b", name_fact)

    # ---- location
    def live(m):
        x = _slot(m.group(1))
        return Fact("location", "location", f"Lives in {x}.", 0.6) if x else None

    def origin(m):
        x = _slot(m.group(1))
        return Fact("location", "origin", f"Is originally from {x}.", 0.5) if x else None

    add(r"(?i:\bi\s+(?:live|stay|reside)\s+in|\bi(?:['’]m|\s+am)\s+(?:based\s+in|living\s+in|staying\s+in|currently\s+in|located\s+in))\s+" + _X + _END, live)
    add(r"(?i:\bi(?:['’]m|\s+am)\s+from)\s+" + _X + _END, origin)
    add(r"(?i:\bmain?)\s+" + _X.replace("{1,48}", "{1,25}") + r"\s+(?i:mein|me|mai)\s+(?i:rehta|rehti|rahta|rahti|rehte|reh\s+raha|reh\s+rahi)\b", live)
    add(r"(?i:\bmain?)\s+" + _X.replace("{1,48}", "{1,25}") + r"\s+(?i:se)\s+(?i:hoon|hun|hu)\b", origin)

    # ---- work
    def works(m):
        x = _slot(m.group(2))
        return Fact("work", "work", f"Works {m.group(1).lower()} {x}.", 0.6) if x else None

    def works_hi(m):
        x = _slot(m.group(1))
        return Fact("work", "work", f"Works at {x}.", 0.6) if x else None

    def occupation(m):
        x = _slot(m.group(1))
        return Fact("work", "occupation", f"Is a {x.lower()}.", 0.6) if x else None

    add(r"(?i:\bi\s+(?:work|am\s+working|['’]m\s+working))\s+(?i:(at|for|in|with))\s+" + _X + _END, works)
    add(r"(?i:\bmain?)\s+" + _X.replace("{1,48}", "{1,25}") + r"\s+(?i:mein|me|mai)\s+(?i:kaam|job)\s+(?i:karta|karti|karte|krta|krti)\b", works_hi)
    add(r"(?i:\bi(?:['’]m|\s+am)\s+an?)\s+((?:[a-z]+\s+){0,2}?(?:" + _OCCUPATIONS + r"))\b", occupation, I)
    add(r"(?i:\bmain?\s+(?:ek\s+)?)((?:[a-z]+\s+)?(?:" + _OCCUPATIONS + r"))\s+(?i:hoon|hun|hu)\b", occupation, I)

    # ---- diet / health
    def diet(m):
        x = m.group(1).lower().replace("nonveg", "non-veg").replace("non veg", "non-veg")
        x = {"veg": "vegetarian", "shakahari": "vegetarian"}.get(x, x)
        return Fact("preference", "diet", f"Diet: {x}.", 0.8, pinned=True)

    def avoids(m):
        x = _slot(m.group(1))
        return Fact("preference", f"avoid:{x.lower()}", f"Does not eat {x}.", 0.75) if x else None

    def allergy(m):
        x = _slot(m.group(1))
        return Fact("health", f"allergy:{x.lower()}", f"Allergic to {x}.", 0.95, pinned=True) if x else None

    diets = r"(vegetarian|vegan|non[- ]?veg(?:etarian)?|eggetarian|jain|pescatarian)"
    add(r"(?i:\bi(?:['’]m|\s+am|\s+eat)\s+(?:a\s+)?)" + diets + r"\b", diet)
    add(r"(?i:\bmain?\s+)(veg|non[- ]?veg|vegetarian|vegan|jain|shakahari)\s+(?i:hoon|hun|hu|hai)\b", diet)
    add(r"(?i:\bi\s+(?:don['’]?t|do\s+not|never)\s+eat)\s+" + _X + _END, avoids)
    add(r"(?i:\bmain?)\s+" + _X.replace("{1,48}", "{1,25}") + r"\s+(?i:nahi|nhi)\s+(?i:khata|khati|khaata|khaati)\b", avoids)
    add(r"(?i:\bi(?:['’]m|\s+am)\s+allergic\s+to)\s+" + _X + _END, allergy)
    add(r"(?i:\bmujhe)\s+" + _X.replace("{1,48}", "{1,25}") + r"\s+(?i:se|ki)\s+(?i:allergy)\s+(?i:hai|h)\b", allergy)

    # ---- likes / dislikes / favourites
    def likes(m):
        verb = m.group(1).lower()
        x = _slot(m.group(2))
        if not x:
            return None
        word = {"love": "Loves", "adore": "Loves", "like": "Likes", "enjoy": "Likes", "prefer": "Prefers"}[verb]
        return Fact("preference", f"like:{x.lower()}", f"{word} {x}.", 0.55)

    def likes_hi(m):
        x = _slot(m.group(1))
        return Fact("preference", f"like:{x.lower()}", f"Likes {x}.", 0.55) if x else None

    def dislikes(m):
        x = _slot(m.group(1))
        return Fact("preference", f"dislike:{x.lower()}", f"Dislikes {x}.", 0.55) if x else None

    def favourite(m):
        a, b = _slot(m.group(1)), _slot(m.group(2))
        return Fact("preference", f"fav:{a.lower()}", f"Favourite {a} is {b}.", 0.6) if a and b else None

    add(r"(?i:\bi\s+(?:really\s+|absolutely\s+|totally\s+|truly\s+)?(love|like|enjoy|prefer|adore))\s+" + _X + _END, likes)
    add(r"(?i:\bmujhe)\s+" + _X.replace("{1,48}", "{1,30}") + r"\s+(?i:bahut\s+|bohot\s+|zyada\s+|bilkul\s+)?(?i:pasand|acha\s+lagta|accha\s+lagta|achha\s+lagta)\b", likes_hi)
    add(r"(?i:\bi\s+(?:really\s+|absolutely\s+)?(?:hate|dislike|can['’]?t\s+stand|cannot\s+stand|don['’]?t\s+like|do\s+not\s+like|am\s+not\s+a\s+fan\s+of|can['’]?t\s+bear))\s+" + _X + _END, dislikes)
    add(r"(?i:\bmujhe)\s+" + _X.replace("{1,48}", "{1,30}") + r"\s+(?i:bilkul\s+)?(?i:pasand\s+nahi|nahi\s+pasand|pasand\s+nhi|nhi\s+pasand)\b", dislikes)
    add(r"(?i:\bmy\s+fav(?:ou?rite)?)\s+([A-Za-z ]{2,20}?)\s+(?i:is|are)\s+" + _X + _END, favourite)
    add(r"(?i:\bmera\s+fav(?:ou?rite)?)\s+([A-Za-z]{2,15})\s+" + _X.replace("{1,48}", "{1,30}") + r"\s+(?i:hai|h)\b", favourite)

    # ---- dates and people
    def birthday(m):
        d = m.group(1).strip()
        return Fact("event", "birthday", f"Birthday is {d}.", 0.9, pinned=True) if _valid_date(d) else None

    def relation(m):
        rel, who = m.group(1).lower(), _name(m.group(2))
        if not who:
            return None
        rel = re.sub(r"\s+", " ", rel)
        return Fact("relation", f"rel:{rel}", f"{rel.capitalize()}'s name is {who}.", 0.75)

    add(r"(?i:\bmy\s+(?:birthday|bday|b['’]day)\s+(?:is|falls)\s+(?:on\s+)?)" + _DATE, birthday)
    add(r"(?i:\bmer[ia]\s+(?:birthday|bday|janamdin|janmdin|janm\s*din))\s+" + _DATE + r"(?i:\s+(?:ko|ka))?(?i:\s+(?:hai|h))?", birthday)
    add(r"(?i:\bmy\s+(" + _RELATIONS_EN + r")(?:['’]s)?(?:\s+name)?\s+is)\s+([A-Z][A-Za-z'’\-]{1,20})", relation)
    add(r"(?i:\bmeri?\s+(" + _RELATIONS_HI + r")(?:\s+(?:ka|ki))?\s+(?:naam|nam))\s+([A-Z][A-Za-z'’\-]{1,20})\s+(?i:hai|h)\b", relation)

    # ---- availability / contact preferences / reminders (these go stale, so they carry a lifetime)
    def free(m):
        prep = (m.group(1) or "").lower()
        x = _slot(m.group(2), min_len=1)
        return Fact("schedule", f"free:{prep}{x.lower()}", f"Is usually free {prep}{x}.", 0.45, ttl_days=60) if x else None

    def callpref(m):
        x = _slot(m.group(1), min_len=1)
        if not x or not _TIMEISH.search(x):
            return None
        return Fact("schedule", "callpref", f"Prefers to be called {x}.", 0.55, ttl_days=120)

    def dnd(m):
        x = _slot(m.group(1), min_len=1)
        if not x or not _TIMEISH.search(x):
            return None
        return Fact("schedule", f"dnd:{x.lower()}", f"Does not want calls or messages {x}.", 0.65, ttl_days=120)

    def remind(m):
        x = _slot(m.group(1), max_len=60)
        return Fact("commitment", f"remind:{x.lower()}", f"Asked to be reminded: {x}.", 0.5, ttl_days=7) if x else None

    add(r"(?i:\bi(?:['’]m|\s+am)(?:\s+usually)?\s+(?:free|available|off))\s+((?i:on|every|after|before|from|during)\s+)?" + _X + _END, free)
    add(r"(?i:\bcall\s+me)\s+((?:only\s+)?(?:after|before|between|on)\s+[^.,!?;\n]{1,30}?)" + _END, callpref, I)
    add(r"(?i:\b(?:don['’]?t|do\s+not|never)\s+(?:call|message|text|ping|disturb)\s+me)\s+((?:before|after|during|on)\s+[^.,!?;\n]{1,30}?)" + _END, dnd, I)
    add(r"(?i:\bremind\s+me)\s+(?i:(?:to|about)\s+)?" + _X + _END, remind)
    add(r"\b" + _X.replace("{1,48}", "{1,40}") + r"\s+(?i:yaad\s+(?:dilana|dila\s+dena|dilaana))\b", remind)

    return r


_RULES = _rules()
_SENTENCE_SPLIT = re.compile(r"[.!?\n;।]+")


def extract_facts(text: str | None) -> list[Fact]:
    """
    Facts the contact states about themselves in `text` (English / Hinglish / a little Devanagari).
    Returns [] when the message is empty or looks like an instruction to the assistant.
    """
    cleaned = clean_text(text, max_chars=1200, single_line=False)
    if not cleaned or looks_like_injection(cleaned):
        return []
    redacted, _ = redact_sensitive(cleaned)

    facts: dict[str, Fact] = {}
    for sentence in _SENTENCE_SPLIT.split(redacted):
        sentence = sentence.strip()
        if not 3 <= len(sentence) <= 240:
            continue
        for pattern, build in _RULES:
            match = pattern.search(sentence)
            if not match:
                continue
            try:
                fact = build(match)
            except (IndexError, KeyError, AttributeError):
                fact = None
            if fact is None:
                continue
            check = prepare_for_storage(fact.text, max_chars=160, trusted=False)
            if not check.ok:
                continue
            facts.setdefault(fact.key or fact.text, fact)
            if len(facts) >= MAX_FACTS_PER_MESSAGE:
                return list(facts.values())
    return list(facts.values())


# ---------------------------------------------------------------- episodes

_GREETING_ONLY = re.compile(
    r"^(?:hi+|hello+|hey+|ok+|okay|k+|kk|thanks?|thank you|thx|good (?:morning|night|evening|afternoon)|gm|gn|haan|ha|nahi|no|yes|yep|hmm+|lol|haha+)\W*$",
    re.I,
)


def extract_episode(text: str | None, ttl_days: int = 45) -> Fact | None:
    """A short redacted quote of what the contact said, for 'you mentioned last week...' recall. None if not worth keeping."""
    check = prepare_for_storage(text, max_chars=220, trusted=False, min_chars=8)
    if not check.ok:
        return None
    t = check.text
    words = t.split()
    if len(words) < 5 or _GREETING_ONLY.match(t):
        return None
    if t.endswith("?") and len(words) < 12:  # a short question to the owner has little long-term value
        return None
    if sum(1 for w in words if w.startswith(("http", "www"))) * 2 >= len(words):
        return None
    return Fact("episode", None, t, 0.25, ttl_days=ttl_days)


def facts_from_message(text: str | None, *, episodes: bool = True, episode_ttl_days: int = 45) -> list[Fact]:
    """Everything worth storing from ONE contact message: facts first, then (maybe) one episode."""
    out: list[Fact] = []
    for line in (text or "").split("\n"):  # the bridge joins a quick burst of messages with newlines
        out.extend(extract_facts(line))
    unique: dict[str, Fact] = {}
    for f in out:
        unique.setdefault(f.key or f.text, f)
    result = list(unique.values())[:MAX_FACTS_PER_MESSAGE]
    if episodes and not result:  # a message that already produced facts is stored as facts, not twice
        episode = extract_episode(text, ttl_days=episode_ttl_days)
        if episode:
            result.append(episode)
    return result


# ---------------------------------------------------------------- ranking

HALF_LIFE_DAYS = 45.0
ALWAYS_ON_IMPORTANCE = 0.9


def _as_aware(dt: datetime | str | None) -> datetime | None:
    """Accepts a datetime or an ISO string (the dashboard-facing dicts carry strings); naive times are taken as UTC."""
    if dt is None or dt == "":
        return None
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        except ValueError:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# The local (hash) embedding only sees shared words, so "any food preference?" would never find "Diet: vegetarian".
# A few broad topics bridge that gap in English and Hinglish. A real embedding model makes this redundant but harmless.
_CONCEPT_WORDS = {
    "food": "food eat eating ate dinner lunch breakfast snack snacks order menu restaurant cafe khana khaana khane nashta "
            "bhookh hungry cook cooking recipe thali biryani pizza burger chai coffee drink diet vegetarian vegan veg nonveg "
            "jain onion garlic spicy sweet allergic allergy peanut dessert tiffin",
    "place": "where kahan kaha address location city town shehar live lives living stay staying area nearby near meet "
             "venue ghar home hometown native",
    "event": "birthday bday anniversary janamdin born wish wishes celebrate celebration festival",
    "work": "work working job office company kaam naukri profession business shift salary career",
    "health": "sick ill illness health doctor medicine medicines allergic allergy fever bukhar pain dard hospital tablet",
    "family": "mother father mummy papa brother sister wife husband kids child children family bhai behen",
}
CONCEPTS: dict[str, frozenset[str]] = {name: frozenset(tokenize(words, drop_stopwords=False)) for name, words in _CONCEPT_WORDS.items()}


def concepts_of(tokens: set[str]) -> set[str]:
    return {name for name, words in CONCEPTS.items() if tokens & words}


def _lexical(query_tokens: set[str], memory_tokens: set[str]) -> float:
    if not query_tokens or not memory_tokens:
        return 0.0
    return len(query_tokens & memory_tokens) / math.sqrt(len(query_tokens) * len(memory_tokens))


def score_memory(
    memory: dict,
    query_tokens: set[str],
    query_vec: list[float] | None,
    query_source: str | None,
    now: datetime,
) -> float:
    """0..~1. Semantic only counts between vectors of the same engine; otherwise keywords carry the match."""
    same_engine = bool(
        query_vec
        and memory.get("embedding") is not None
        and memory.get("embeddingSource")
        and memory.get("embeddingSource") == query_source
        and len(memory["embedding"]) == len(query_vec)
    )
    memory_tokens = set(tokenize(memory.get("memoryText", "")))
    lex = _lexical(query_tokens, memory_tokens)
    topic = 0.20 if concepts_of(query_tokens) & concepts_of(memory_tokens) else 0.0
    if same_engine:
        base = 0.50 * max(0.0, cosine_similarity(query_vec, memory["embedding"])) + 0.25 * lex + topic
    else:
        base = 0.70 * lex + topic

    seen = _as_aware(memory.get("lastSeenAt")) or _as_aware(memory.get("createdAt")) or now
    age_days = max(0.0, (now - seen).total_seconds() / 86400.0)
    recency = 0.5 ** (age_days / HALF_LIFE_DAYS)
    importance = float(memory.get("importance") if memory.get("importance") is not None else 0.3)
    bonus = (0.10 if memory.get("pinned") else 0.0) + min(0.05, 0.005 * int(memory.get("hits") or 0))
    # Importance / recency / pinned only break ties between RELEVANT memories. Without this gate an important fact
    # would clear the threshold for every message ("Diet: vegetarian" showing up when asked about the weather).
    gate = min(1.0, base / 0.12)
    return base + gate * (0.10 * importance + 0.08 * recency + bonus)


def rank_memories(
    query_text: str,
    query_vec: list[float] | None,
    query_source: str | None,
    candidates: list[dict],
    *,
    now: datetime | None = None,
    limit: int = 5,
    min_score: float = 0.22,
    max_always_on: int = 3,
) -> list[dict]:
    """
    Picks the memories for one prompt. Expired items and legacy raw turns are never returned. The few most important
    pinned facts (name, allergies, birthday) are always included; the rest must beat `min_score`.
    """
    now = _as_aware(now) or datetime.now(timezone.utc)
    query_tokens = set(tokenize(query_text))

    live: list[dict] = []
    for m in candidates:
        expires = _as_aware(m.get("expiresAt"))
        if expires and expires <= now:
            continue
        if m.get("kind") == "turn":
            continue
        live.append(m)

    scored = [(score_memory(m, query_tokens, query_vec, query_source, now), m) for m in live]

    always = sorted(
        (item for item in scored if item[1].get("pinned") and float(item[1].get("importance") or 0) >= ALWAYS_ON_IMPORTANCE),
        key=lambda item: (-float(item[1].get("importance") or 0), -item[0]),
    )[:max_always_on]
    chosen_ids = {id(m) for _, m in always}

    rest = sorted(
        (item for item in scored if id(item[1]) not in chosen_ids and item[0] >= min_score),
        key=lambda item: -item[0],
    )
    always_ids = {id(m) for _, m in always}
    picked = always + rest[: max(0, limit - len(always))]
    return [{**m, "score": round(s, 3), "alwaysOn": id(m) in always_ids} for s, m in picked]

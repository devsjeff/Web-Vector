"""
style_learning.py - the assistant LEARNS how each person writes, so replies sound like a real Indian chat, not a bot.

No model training and no stored chat logs. For every contact we keep a small numeric profile that is updated after each
message with an exponential moving average, so it follows a person as their style changes:

  - language mix        Hinglish (Roman Hindi + English), Devanagari Hindi, other Indian scripts, English
  - message length      average words
  - emoji               how often, and which ones
  - casing / punctuation lowercase typing, full stops
  - formality           sir / ji / please / aap  versus  yaar / bro / lol
  - address + slang     only words from a fixed list (bhai, yaar, arre, scene ...), never free text

Two sides are learned separately:
  CONTACT  how they write to you  -> mirror their language and energy
  OWNER    how YOU write to them  -> the assistant sounds like you (only your own typed messages count; replies the
           assistant itself sent are excluded by a flag from the bridge AND by a hash guard, so it never learns from itself)

The prompt gets a short description built from the numbers and the fixed word lists. Raw message text never enters the
profile, so a contact cannot plant instructions through it, and nothing private is kept.
"""
import hashlib
import re

from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.embeddings import tokenize
from FastAPI_WebAuth.AI_AI_AI_AI_AI_AI.memory_safety import clean_text, prepare_for_storage

PROFILE_VERSION = 1
MIN_SAMPLES = 3  # below this the profile is too thin to steer replies
FULL_CONFIDENCE_AT = 20  # contact messages needed for confidence 1.0
OWNER_MIN_SAMPLES = 5
EMA_FLOOR = 0.12  # after the warm-up a new message always moves the numbers by at least 12%
SEEN_LIMIT = 80
BOT_HASH_LIMIT = 40
COUNTER_LIMIT = 12
COUNTER_DECAY = 0.97
MAX_MESSAGE_CHARS = 700

# ---------------------------------------------------------------- fixed vocabularies (nothing here comes from users)

# Roman-script Hindi words that are not ordinary English words.
HINGLISH_WORDS = frozenset(
    """
    hai hain nahi nahin nhi kya kyun kyu kaise kaisa kaisi accha acha achha theek thik yaar bhai bhaiya arre arey abhi kal
    mujhe mera meri mere tum aap hoon tha thi bahut bohot zyada kuch koi chalo chal batao bata dekho suno samajh pata matlab
    lekin aur toh bhi karo karna kiya ghar khana paisa bindaas jaldi wala wali kyunki isliye kaun kahan kab kitna kitni haan
    namaste shukriya dhanyavaad sahi galat mast jhakaas bakwas pagal dost behen mummy papa didi bhabhi chacha chachi mausi nana
    nani dada dadi bete beta beti aaj raat subah shaam khush udaas gussa pyaar ishq dil zindagi duniya log saath wapas phir
    abhi tak liye wahan yahan idhar udhar bilkul pakka ekdum jaise waise aisa aisi kuchh milte milenge aana jana ruko
    """.split()
)
SLANG_WORDS = frozenset(
    "arre arey oye scene bindaas jugaad timepass mast jhakaas sahi pakka ekdum chill chalta bakwas haanji".split()
)
PEER_ADDRESS = frozenset("bhai yaar dost bro buddy mate dude jaan baby".split())
ALL_ADDRESS = PEER_ADDRESS | frozenset("bhaiya sir madam maam ma'am ji beta bete didi bhabhi boss uncle aunty aunt sweetheart".split())
SHORT_FORMS = frozenset(
    "pls plz u ur r k kk thx tnx ty idk brb btw omg lol lmao gm gn tc asap np nvm bcoz coz cuz msg hbd wru hru ikr".split()
)
FORMAL_WORDS = frozenset(
    "sir madam maam ma'am ji please kindly regards namaste dhanyawad dhanyavaad respected thanks thank aap shukriya".split()
)
INFORMAL_WORDS = frozenset("yaar bro bhai abe oye lol lmao haha hahaha dude bruh arre arey scene chill tu tera teri".split())

_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U0001F000-\U0001F2FF☀-➿⭐⭕✅❌✨‼⁉⌚-⏿]"
)
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’]*")
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_OTHER_INDIC = re.compile(r"[ঀ-෿]")

LANG_KEYS = ("hinglish", "english", "devanagari", "other_indic")


# ---------------------------------------------------------------- profile shape


def _empty_side() -> dict:
    return {
        "n": 0,
        "lang": {k: 0.0 for k in LANG_KEYS},
        "avg_words": 0.0,
        "emoji_rate": 0.0,
        "emoji": {},
        "formality": 0.5,
        "lowercase": 0.0,
        "period_end": 0.0,
        "address": {},
        "slang": {},
        "short": {},
    }


def empty_profile() -> dict:
    return {"v": PROFILE_VERSION, **_empty_side(), "seen": [], "bot_hashes": [], "owner": _empty_side()}


def _merge_side(raw: dict | None) -> dict:
    side = _empty_side()
    if not isinstance(raw, dict):
        return side
    for key, default in side.items():
        value = raw.get(key)
        if isinstance(default, dict) and isinstance(value, dict):
            side[key] = {str(k): float(v) for k, v in value.items() if isinstance(v, (int, float))}
            if key == "lang":
                side["lang"] = {k: float(value.get(k, 0.0) or 0.0) for k in LANG_KEYS}
        elif isinstance(default, (int, float)) and isinstance(value, (int, float)):
            side[key] = type(default)(value)
    return side


def normalize_profile(raw: dict | None) -> dict:
    """Accepts whatever is stored (None, partial, older version) and returns a complete, safe profile."""
    profile = empty_profile()
    if not isinstance(raw, dict):
        return profile
    profile.update(_merge_side(raw))
    profile["owner"] = _merge_side(raw.get("owner"))
    profile["seen"] = [str(x) for x in (raw.get("seen") or [])][-SEEN_LIMIT:]
    profile["bot_hashes"] = [str(x) for x in (raw.get("bot_hashes") or [])][-BOT_HASH_LIMIT:]
    return profile


# ---------------------------------------------------------------- reading ONE message


def text_hash(text: str) -> str:
    return hashlib.sha1(re.sub(r"\s+", " ", (text or "").strip().lower()).encode("utf-8")).hexdigest()[:12]


def classify_language(text: str) -> str | None:
    """'devanagari' | 'other_indic' | 'hinglish' | 'english' | None (emoji only / no letters)."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    if len(_DEVANAGARI.findall(text)) / len(letters) >= 0.3:
        return "devanagari"
    if len(_OTHER_INDIC.findall(text)) / len(letters) >= 0.3:
        return "other_indic"
    words = [w.lower().strip("'’") for w in _WORD_RE.findall(text)]
    if not words:
        return None
    hits = sum(1 for w in words if w in HINGLISH_WORDS)
    if hits >= 2 or (hits >= 1 and len(words) <= 4):
        return "hinglish"
    return "english"


def analyse_message(text: str) -> dict | None:
    """The numbers for one message, or None when it carries no style signal (empty, link only, huge forward)."""
    t = clean_text(_URL_RE.sub(" ", text or ""), max_chars=MAX_MESSAGE_CHARS + 1, single_line=False)
    if not t or len(t) > MAX_MESSAGE_CHARS:
        return None
    emojis = _EMOJI_RE.findall(t)
    words = [w.lower().strip("'’") for w in _WORD_RE.findall(t)]
    lang = classify_language(t)
    if lang is None and not emojis:
        return None

    latin_letters = [c for c in re.sub(r"\bI\b", "", t) if c.isalpha() and c.isascii()]
    lowercase = None
    if len(latin_letters) >= 4:
        lowercase = 0.0 if any(c.isupper() for c in latin_letters) else 1.0

    formal = any(w in FORMAL_WORDS for w in words)
    informal = any(w in INFORMAL_WORDS for w in words)
    formality = 0.5 + (0.35 if formal else 0.0) - (0.35 if informal else 0.0)

    word_count = len(words) + len(_DEVANAGARI.findall(t)) // 4 if lang in ("devanagari", "other_indic") else len(words)
    return {
        "lang": lang,
        "words": max(word_count, 1 if emojis else 0),
        "has_emoji": 1.0 if emojis else 0.0,
        "emojis": emojis,
        "lowercase": lowercase,
        "formality": formality,
        "period_end": 1.0 if t.rstrip().endswith(".") else 0.0,
        "address": [w for w in set(words) if w in ALL_ADDRESS],
        "slang": [w for w in set(words) if w in SLANG_WORDS],
        "short": [w for w in set(words) if w in SHORT_FORMS],
    }


# ---------------------------------------------------------------- updating the numbers


def _ema(old: float, sample: float, alpha: float) -> float:
    return old + alpha * (sample - old)


def _bump(counter: dict, items: list[str]) -> None:
    for key in list(counter):
        counter[key] *= COUNTER_DECAY
        if counter[key] < 0.3:
            del counter[key]
    for item in items:
        counter[item] = counter.get(item, 0.0) + 1.0
    if len(counter) > COUNTER_LIMIT:
        for key, _ in sorted(counter.items(), key=lambda kv: kv[1])[: len(counter) - COUNTER_LIMIT]:
            del counter[key]


def learn_message(side: dict, text: str) -> bool:
    """Folds one message into `side` (the contact side or the owner side). Returns False if it had no signal."""
    a = analyse_message(text)
    if a is None:
        return False
    alpha = max(1.0 / (side["n"] + 1), EMA_FLOOR)

    side["avg_words"] = _ema(side["avg_words"], float(a["words"]), alpha)
    side["emoji_rate"] = _ema(side["emoji_rate"], a["has_emoji"], alpha)
    side["formality"] = _ema(side["formality"], a["formality"], alpha)
    side["period_end"] = _ema(side["period_end"], a["period_end"], alpha)
    if a["lowercase"] is not None:
        side["lowercase"] = _ema(side["lowercase"], a["lowercase"], alpha)
    if a["lang"] is not None:
        for key in LANG_KEYS:
            side["lang"][key] = _ema(side["lang"][key], 1.0 if key == a["lang"] else 0.0, alpha)

    _bump(side["emoji"], a["emojis"])
    _bump(side["address"], a["address"])
    _bump(side["slang"], a["slang"])
    _bump(side["short"], a["short"])
    side["n"] += 1
    return True


def remember_bot_reply(profile: dict, reply: str) -> dict:
    """Records a hash of a reply WE sent, so it is never mistaken for the owner typing it themselves."""
    p = normalize_profile(profile)
    h = text_hash(reply)
    if h not in p["bot_hashes"]:
        p["bot_hashes"].append(h)
    p["bot_hashes"] = p["bot_hashes"][-BOT_HASH_LIMIT:]
    return p


def learn_from_event(profile: dict | None, history: list[dict], current: dict | None = None) -> dict:
    """
    history / current items: {"id": str, "text": str, "from_me": bool, "by_bot": bool}.
    Every message is learned ONCE (tracked by id), because the bridge re-sends the recent history with each event.
    """
    p = normalize_profile(profile)
    seen = list(p["seen"])
    seen_set = set(seen)
    bot_hashes = set(p["bot_hashes"])

    for m in [*history, *([current] if current else [])]:
        mid = str(m.get("id") or "")
        text = m.get("text") or ""
        if not text.strip() or (mid and mid in seen_set):
            continue
        if m.get("from_me"):
            if not (m.get("by_bot") or text_hash(text) in bot_hashes):
                learn_message(p["owner"], text)
        else:
            learn_message(p, text)
        if mid:
            seen.append(mid)
            seen_set.add(mid)

    p["seen"] = seen[-SEEN_LIMIT:]
    return p


# ---------------------------------------------------------------- examples of how the owner really replies


def capture_examples(history: list[dict], bot_hashes: list[str] | set[str] | None = None, max_chars: int = 160) -> list[dict]:
    """
    Pairs of (what the contact said -> what the OWNER personally answered), taken from recent history.
    Replies the assistant sent are skipped. Both sides are screened and redacted; contact text must not look like an
    instruction (examples are shown to the LLM, so they are an injection surface like any other memory).
    """
    hashes = set(bot_hashes or [])
    out: list[dict] = []
    for i, m in enumerate(history):
        if not m.get("from_me") or m.get("by_bot") or text_hash(m.get("text") or "") in hashes:
            continue
        prev = history[i - 1] if i > 0 else None
        if not prev or prev.get("from_me"):
            continue
        says = prepare_for_storage(prev.get("text"), max_chars=max_chars, trusted=False, min_chars=2)
        reply = prepare_for_storage(m.get("text"), max_chars=max_chars, trusted=True, min_chars=2)
        if says.ok and reply.ok and m.get("id"):
            out.append({"messageId": str(m["id"]), "contactSays": says.text, "youReply": reply.text})
    return out


def pick_examples(examples: list[dict], query_text: str, limit: int = 3) -> list[dict]:
    """
    The few examples most like the message being answered. Examples the owner taught on purpose come first on ties;
    with no keyword overlap at all the newest ones are used (they still show the owner's voice).
    """
    q = set(tokenize(query_text))

    def overlap(ex: dict) -> float:
        t = set(tokenize(ex.get("contactSays", "")))
        return len(q & t) / ((len(q) * len(t)) ** 0.5) if q and t else 0.0

    ranked = sorted(
        enumerate(examples),
        key=lambda item: (-overlap(item[1]), item[1].get("source") != "taught", item[0]),
    )
    return [ex for _, ex in ranked[:limit]]


# ---------------------------------------------------------------- describing the profile


def confidence(profile: dict) -> float:
    return round(min(1.0, normalize_profile(profile)["n"] / FULL_CONFIDENCE_AT), 2)


def dominant_language(side: dict) -> str:
    """'hinglish' | 'english' | 'devanagari' | 'other_indic' | 'mixed' | 'unknown'."""
    if side["n"] == 0:
        return "unknown"
    key, value = max(side["lang"].items(), key=lambda kv: kv[1])
    return key if value >= 0.45 else "mixed"


def is_indian_signal(profile: dict | None) -> bool:
    """True when the contact (or the owner, writing to them) clearly uses Hinglish or an Indian script."""
    p = normalize_profile(profile)
    for side in (p, p["owner"]):
        if side["n"] >= MIN_SAMPLES:
            share = side["lang"]["hinglish"] + side["lang"]["devanagari"] + side["lang"]["other_indic"]
            if share >= 0.35:
                return True
    return False


def _top(counter: dict, limit: int, allowed: frozenset | None = None) -> list[str]:
    items = [(k, v) for k, v in counter.items() if allowed is None or k in allowed]
    return [k for k, _ in sorted(items, key=lambda kv: -kv[1])[:limit]]


_LANG_TEXT = {
    "hinglish": "Hinglish (Hindi in Roman letters mixed with English)",
    "english": "English",
    "devanagari": "Hindi in Devanagari script",
    "other_indic": "an Indian regional language and script",
    "mixed": "a mix of languages",
}


def _length_text(avg_words: float) -> tuple[str, int]:
    target = max(3, min(45, round(avg_words * 1.4)))
    if avg_words <= 4:
        return f"very short messages (about {round(avg_words)} words)", target
    if avg_words <= 10:
        return f"short messages (about {round(avg_words)} words)", target
    if avg_words <= 25:
        return f"medium messages (about {round(avg_words)} words)", target
    return f"long messages (about {round(avg_words)} words)", min(60, target)


def _describe_side(side: dict, *, peer_only: bool) -> list[str]:
    lines: list[str] = []
    lang = dominant_language(side)
    if lang in _LANG_TEXT:
        lines.append(f"Language: {_LANG_TEXT[lang]}.")
    length_text, target = _length_text(side["avg_words"])
    lines.append(f"Length: {length_text}; aim for about {target} words unless a detailed answer is needed.")

    top_emoji = _top(side["emoji"], 3)
    if side["emoji_rate"] >= 0.5 and top_emoji:
        lines.append(f"Emoji: used in most messages ({' '.join(top_emoji)}); 1-2 emojis are natural.")
    elif side["emoji_rate"] >= 0.15 and top_emoji:
        lines.append(f"Emoji: occasional ({' '.join(top_emoji)}).")
    elif side["emoji_rate"] < 0.15:
        lines.append("Emoji: rarely used; avoid emojis.")

    if side["formality"] >= 0.65:
        lines.append("Formality: formal and polite (sir/ji/please); stay courteous.")
    elif side["formality"] <= 0.35:
        lines.append("Formality: very casual and friendly.")
    if side["lowercase"] >= 0.7 and side["formality"] < 0.55:
        lines.append("Casing: types in lowercase with light punctuation; casual lowercase is fine.")
    elif side["period_end"] >= 0.6:
        lines.append("Punctuation: complete sentences with full stops.")

    address = _top(side["address"], 2, PEER_ADDRESS if peer_only else ALL_ADDRESS)
    if address and side["formality"] < 0.6:
        lines.append(f"Address terms: {', '.join(address)}.")
    slang = _top(side["slang"], 3, SLANG_WORDS)
    if slang and side["formality"] < 0.6:
        lines.append(f"Casual words they use: {', '.join(slang)} (use sparingly).")
    return lines


def render_style_guidance(profile: dict | None) -> list[str]:
    """Lines for the system prompt. Empty until at least MIN_SAMPLES messages were seen. Built from numbers and fixed words only."""
    p = normalize_profile(profile)
    lines: list[str] = []

    if p["owner"]["n"] >= OWNER_MIN_SAMPLES:
        lines.append(f"How the account owner personally writes to this contact (learned from {p['owner']['n']} of their own messages). Sound like this:")
        lines += [f"- {x}" for x in _describe_side(p["owner"], peer_only=False)]
    if p["n"] >= MIN_SAMPLES:
        lines.append(f"How this contact writes (learned from {p['n']} of their messages). Mirror their language and energy:")
        lines += [f"- {x}" for x in _describe_side(p, peer_only=True)]
    if lines:
        lines.append(
            "Use the owner's voice when it is known, otherwise mirror the contact. Never copy their exact sentences, "
            "never imitate rudeness or abuse, and keep this style secondary to the safety rules."
        )
    return lines


def summarize_profile(profile: dict | None) -> dict:
    """What the dashboard shows. Numbers and whitelisted words only."""
    p = normalize_profile(profile)
    side = p
    length_text, target = _length_text(side["avg_words"])
    lang = dominant_language(side)

    bits = []
    if side["n"] >= MIN_SAMPLES:
        bits.append(f"Writes {_LANG_TEXT.get(lang, 'in a mix of languages')}")
        bits.append(length_text.replace(" messages", ""))
        if side["emoji_rate"] >= 0.15:
            bits.append("likes " + " ".join(_top(side["emoji"], 3)))
        if side["lowercase"] >= 0.7:
            bits.append("mostly lowercase")
        peers = _top(side["address"], 2, PEER_ADDRESS)
        if peers:
            bits.append("calls you " + "/".join(peers))
    summary = ", ".join(bits) + "." if bits else "Still learning - needs a few more messages."

    def side_out(s: dict) -> dict:
        return {
            "messageCount": s["n"],
            "language": dominant_language(s),
            "languageMix": {k: round(v, 2) for k, v in s["lang"].items()},
            "avgWords": round(s["avg_words"], 1),
            "emojiRate": round(s["emoji_rate"], 2),
            "topEmojis": _top(s["emoji"], 3),
            "formality": round(s["formality"], 2),
            "lowercase": s["lowercase"] >= 0.7,
            "addressTerms": _top(s["address"], 3, ALL_ADDRESS),
            "slangTerms": _top(s["slang"], 3, SLANG_WORDS),
            "shortForms": _top(s["short"], 3, SHORT_FORMS),
        }

    return {
        **side_out(p),
        "confidence": confidence(p),
        "targetReplyWords": target,
        "summary": summary,
        "ownerStyle": side_out(p["owner"]),
        "ownerConfidence": round(min(1.0, p["owner"]["n"] / (OWNER_MIN_SAMPLES * 2)), 2),
    }

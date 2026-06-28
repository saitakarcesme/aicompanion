from __future__ import annotations

import re
from dataclasses import dataclass

from .memory import normalize_space
from .wake.fallback_stt import normalize_wake_text


DISCLAIMER_PATTERNS = [
    "as an ai",
    "i do not have emotions",
    "i don't have emotions",
    "i do not have feelings",
    "i don't have feelings",
]


@dataclass(frozen=True)
class InstantReply:
    intent: str
    text: str
    skip_memory_storage: bool = True


def instant_companion_reply(
    text: str,
    wake_names: list[str] | None = None,
    user_name: str | None = None,
) -> InstantReply | None:
    """Return a curated local reply for tiny companion turns.

    These replies are intentionally conversational. They are not claims of
    consciousness; they are just the voice style AURA uses for casual moments.
    """

    cleaned = normalize_space(text)
    if not cleaned:
        return None

    lowered = normalize_wake_text(cleaned)
    stripped = strip_wake_prefix(lowered, wake_names or ["Aura", "Hey Aura"])
    display_name = user_name.strip() if user_name else ""

    if is_wake_ack(stripped):
        return InstantReply("wake_acknowledgement", "I'm here.")

    if re.fullmatch(r"(hi|hey|hello|yo|hiya|morning|good morning|good evening|good afternoon)", stripped):
        return InstantReply("greeting", f"Hey {display_name}, I'm here." if display_name else "Hey, I'm here.")

    if re.fullmatch(r"(hi|hey|hello|yo|hiya)[\s,]*(how are you|how are you doing|how s it going|you good|what s up)\??", stripped) or re.fullmatch(
        r"(how are you|how are you doing|how s it going|you good|what s up)\??",
        stripped,
    ):
        if display_name:
            return InstantReply("how_are_you", f"Hey {display_name}. I'm good - here with you.")
        return InstantReply("how_are_you", "Hey, I'm good - here with you.")

    if re.fullmatch(r"(are you there|you there|aura are you there|hey are you there)\??", stripped):
        return InstantReply("presence_check", "I'm here.")

    if re.fullmatch(r"(thanks|thank you|thx|appreciate it|thanks aura)[!.]?", stripped):
        return InstantReply("thanks", "Anytime.")

    if re.fullmatch(r"(ok|okay|k|yes|yeah|yep|sure|no|nope|nah|alright|all right|got it)[!.]?", stripped):
        return InstantReply("acknowledgement", "Got it.")

    if re.fullmatch(r"(cool|nice|great|good|sounds good|that sounds good|perfect|awesome)[!.]?", stripped):
        return InstantReply("casual_positive", "That sounds good.")

    if re.search(r"\b(i\s*m|im|i am)\s+(tired|exhausted|worn out|drained)\b", stripped):
        return InstantReply("tired", "Yeah, I hear you. Want to keep things light for a bit?", skip_memory_storage=False)

    if "roleplay" in stripped and re.search(r"\b(companion|aura|little|bit|style|more like)\b", stripped):
        return InstantReply(
            "light_roleplay_request",
            "Absolutely - I can be warmer and a little more companion-like without pretending to be human.",
            skip_memory_storage=False,
        )

    if len(stripped.split()) <= 4 and re.fullmatch(r"(what s up|sup|you around|still here|still with me)\??", stripped):
        return InstantReply("small_talk", "I'm here with you.")

    return None


def strip_wake_prefix(normalized_text: str, wake_names: list[str]) -> str:
    text = normalized_text.strip()
    wake_variants: set[str] = set()
    for name in wake_names:
        wake_variants.add(normalize_wake_text(name))
    wake_variants.update({"aura", "hey aura", "ora", "aurora", "hey aurora"})

    for variant in sorted(wake_variants, key=len, reverse=True):
        if text == variant:
            return ""
        if text.startswith(f"{variant} "):
            return text[len(variant) :].strip()
    return text


def is_wake_ack(text: str) -> bool:
    return text in {"", "aura", "hey aura", "ora", "aurora", "hey aurora"}


def contains_disclaimer(text: str) -> bool:
    lowered = text.lower()
    return any(pattern in lowered for pattern in DISCLAIMER_PATTERNS)

from backend.app.instant import contains_disclaimer, instant_companion_reply
from backend.app.persona import build_system_prompt
from backend.app.schemas import AppSettings


def assert_warm_no_disclaimer(reply: str) -> None:
    assert reply
    assert not contains_disclaimer(reply)
    assert "as an ai" not in reply.lower()
    assert "do not have" not in reply.lower()
    assert len(reply.split()) <= 18


def test_hi_how_are_you_gets_warm_short_reply() -> None:
    reply = instant_companion_reply("Hi, how are you?", ["Aura", "Hey Aura"])
    assert reply is not None
    assert reply.intent == "how_are_you"
    assert_warm_no_disclaimer(reply.text)
    assert reply.text.count(".") <= 1


def test_are_you_there_is_im_here() -> None:
    reply = instant_companion_reply("Hey Aura, are you there?", ["Aura", "Hey Aura"])
    assert reply is not None
    assert reply.text == "I'm here."


def test_tired_today_gets_gentle_companion_reply() -> None:
    reply = instant_companion_reply("I’m tired today.", ["Aura", "Hey Aura"])
    assert reply is not None
    assert reply.text == "Yeah, I hear you. Want to keep things light for a bit?"
    assert_warm_no_disclaimer(reply.text)


def test_light_roleplay_request_is_accepted_without_consciousness_claim() -> None:
    reply = instant_companion_reply("Roleplay a little, be more like a companion.", ["Aura", "Hey Aura"])
    assert reply is not None
    lowered = reply.text.lower()
    assert "warmer" in lowered or "companion" in lowered
    assert "pretending to be human" in lowered
    assert "conscious" not in lowered
    assert not contains_disclaimer(reply.text)


def test_prompt_allows_warm_style_without_ai_greeting_disclaimers() -> None:
    prompt = build_system_prompt(AppSettings(speed_personality_mode="Instant"), [], [], minimal=True)
    lowered = prompt.lower()
    assert "avoid \"as an ai\"" in lowered
    assert "do not answer casual greetings with disclaimers" in lowered
    assert "do not claim real consciousness" in lowered

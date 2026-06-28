from backend.app.memory import extract_memory_candidates, keyword_terms
from backend.app.persona import build_system_prompt
from backend.app.schemas import AppSettings, MemoryItem


def test_extracts_preference_memory() -> None:
    candidates = extract_memory_candidates("Remember that I prefer concise replies in the morning.")
    assert candidates
    assert "prefer concise replies" in candidates[0].text.lower()


def test_keyword_terms_ignores_short_words() -> None:
    assert "project" in keyword_terms("Can you remember my project about local voice companions?")
    assert "you" not in keyword_terms("Can you remember my project?")


def test_persona_includes_style_and_memory() -> None:
    prompt = build_system_prompt(
        AppSettings(companion_style="Witty", reply_length="Very short"),
        [MemoryItem(id=1, text="User likes short replies.", importance=0.7)],
    )
    assert "lightly funny" in prompt
    assert "User likes short replies." in prompt

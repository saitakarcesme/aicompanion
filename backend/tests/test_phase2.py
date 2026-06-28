from backend.app.actions.registry import ActionRegistry
from backend.app.main import detect_wake_phrase, strip_leading_wake_name
from backend.app.memory import MemoryStore


def test_wake_phrase_detection_extracts_command() -> None:
    detected, command, wake_name = detect_wake_phrase(
        "Hey Aura, note that I need to test the iPhone version tomorrow.",
        ["Aura", "Hey Aura"],
    )
    assert detected is True
    assert wake_name == "Hey Aura"
    assert command == "note that I need to test the iPhone version tomorrow"


def test_strip_leading_wake_name() -> None:
    assert strip_leading_wake_name("Aura, what do you remember?", ["Aura"]) == "what do you remember?"


def test_note_action_saves_note(tmp_path) -> None:
    store = MemoryStore(tmp_path / "aura.sqlite")
    store.init_db()
    registry = ActionRegistry(store)
    intent = registry.detect("Aura, note that I need to test the iPhone version tomorrow.")
    assert intent is not None
    result = registry.execute(intent)
    assert result.status == "executed"
    notes = store.list_notes()
    assert notes
    assert "test the iPhone version tomorrow" in notes[0].text


def test_note_action_lists_and_reads_latest(tmp_path) -> None:
    store = MemoryStore(tmp_path / "aura.sqlite")
    store.init_db()
    store.save_note("first useful note")
    store.save_note("second useful note")
    registry = ActionRegistry(store)

    list_intent = registry.detect("Aura, list my notes")
    assert list_intent is not None
    list_result = registry.execute(list_intent)
    assert "second useful note" in list_result.message

    latest_intent = registry.detect("read my latest note")
    assert latest_intent is not None
    latest_result = registry.execute(latest_intent)
    assert "second useful note" in latest_result.message


def test_memory_edit_pin_delete(tmp_path) -> None:
    store = MemoryStore(tmp_path / "aura.sqlite")
    store.init_db()
    memory_id = store.save_memory("User likes short warm replies.", 0.8, None)
    assert memory_id is not None
    updated = store.update_memory(memory_id, pinned=True, text="User likes concise warm replies.")
    assert updated is not None
    assert updated.pinned is True
    assert "concise" in updated.text
    assert store.delete_memory(memory_id) is True

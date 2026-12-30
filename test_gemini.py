import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from agent import extract_details


def test_gemini_uses_google_endpoint(monkeypatch):
    import langchain_openai

    captured = {}
    def model(**kwargs):
        captured.update(kwargs)
        return FakeListChatModel(responses=[
            '{"problem":"fridge not cooling","landmark":"Main Gate","preferred_slot":"09:00"}'
        ])

    monkeypatch.setenv("REPAIR_PROVIDER", "gemini")
    monkeypatch.setenv("REPAIR_MODEL", "test-gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-only-not-a-real-key")
    monkeypatch.setattr(langchain_openai, "ChatOpenAI", model)
    result = extract_details("My fridge not cooling, near Main Gate, at 9 am")
    assert result["preferred_slot"] == "09:00"
    assert captured["base_url"] == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert captured["model"] == "test-gemini"
    assert captured["api_key"] == "test-only-not-a-real-key"
    assert captured["use_responses_api"] is False


def test_gemini_requires_key(monkeypatch):
    monkeypatch.setenv("REPAIR_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        extract_details("My fridge not cooling, near Main Gate, at 9 am")

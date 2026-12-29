import pytest
from pathlib import Path

from agent import Event, Knowledge, Scheduler, demo_events, extract_details


@pytest.mark.parametrize("index,action", [
    (0, "handoff"), (1, "handoff"), (2, "handoff"), (3, "handoff"),
    (4, "handoff"), (5, "handoff"), (6, "handoff"), (7, "optout"),
    (8, "cancelled"), (9, "confirmed"),
])
def test_required_scenarios(index, action):
    result = Scheduler().process(demo_events()[index])
    assert result["action"] == action
    assert result["reason"]


def test_cancellation_fills_waiting_without_double_booking():
    scheduler = Scheduler()
    result = scheduler.process(Event(visit_id=1, key="2"))
    assert result["waiting_visit"] == 11
    assert scheduler.visits[1].status == "cancelled"
    assert scheduler.visits[11].slot == "09:00"
    booked = [(v.technician, v.slot) for v in scheduler.visits.values() if v.status == "booked"]
    assert len(booked) == len(set(booked))


def test_reschedule_to_free_slot():
    scheduler = Scheduler()
    result = scheduler.process(Event(visit_id=2, key="3",
        message="Problem: fan stopped; landmark: Station; slot: 16:00"))
    assert result["action"] == "rescheduled"
    assert scheduler.visits[2].slot == "16:00"
    assert result["waiting_visit"] == 11


def test_full_slot_keeps_original():
    scheduler = Scheduler()
    result = scheduler.process(demo_events()[4])
    assert result["action"] == "handoff"
    assert scheduler.visits[5].slot == "11:00"


def test_opt_out_persists_for_session():
    scheduler = Scheduler()
    scheduler.process(Event(visit_id=1, key="1", message="Do not call me again"))
    result = scheduler.process(Event(visit_id=1, key="2"))
    assert result["action"] == "handoff"
    assert scheduler.visits[1].status == "booked"


def test_hindi_details_and_knowledge():
    details = extract_details("समस्या: फ्रिज खराब; लैंडमार्क: मंदिर; समय: सुबह 11 बजे")
    assert details == {"problem": "फ्रिज खराब", "landmark": "मंदिर", "preferred_slot": "11:00"}
    answer, source = Knowledge().answer("What is the diagnostic visit fee?")
    assert "299" in answer and source == "diagnostic_fee"
    assert Knowledge().answer("How much is the repair cost?") == ("", "")


def test_repeat_cancel_does_not_fill_twice():
    scheduler = Scheduler()
    scheduler.process(Event(visit_id=1, key="2"))
    assert scheduler.process(Event(visit_id=1, key="2"))["action"] == "handoff"
    assert len(scheduler.waiting) == 3


def test_known_faq_routes_to_answer():
    result = Scheduler().process(Event(visit_id=1, key="1", message="What is the diagnostic visit fee?"))
    assert result["action"] == "answered"
    assert "299" in result["reply"]


def test_bilingual_sample_file():
    lines = Path(__file__).with_name("samples.jsonl").read_text(encoding="utf-8").splitlines()
    events = [Event.model_validate_json(line) for line in lines if line.strip()]
    assert len(events) == 10
    scheduler = Scheduler()
    results = [scheduler.process(event) for event in events]
    assert [r["action"] for r in results] == [
        "handoff", "handoff", "handoff", "handoff", "handoff",
        "handoff", "handoff", "optout", "cancelled", "confirmed",
    ]


def test_spoken_hindi_slot():
    details = extract_details("समस्या: पंखा खराब; लैंडमार्क: मंदिर; समय: दोपहर 2 बजे")
    assert details["preferred_slot"] == "14:00"


def test_optional_model_path_uses_structured_parser(monkeypatch):
    import langchain_openai
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    monkeypatch.setenv("REPAIR_MODEL", "test-model")
    monkeypatch.setattr(langchain_openai, "ChatOpenAI", lambda **kwargs: FakeListChatModel(
        responses=['{"problem":"fan stopped","landmark":"Station","preferred_slot":"16:00"}']))
    assert extract_details("Problem: fan stopped; landmark: Station; slot: 16:00") == {
        "problem": "fan stopped", "landmark": "Station", "preferred_slot": "16:00"}


def test_training_examples_match_extractor():
    import json
    lines = Path(__file__).with_name("training_examples.jsonl").read_text(encoding="utf-8").splitlines()
    examples = [json.loads(line) for line in lines if line.strip()]
    assert len(examples) == 10
    for example in examples:
        assert extract_details(example["input"]) == example["output"]

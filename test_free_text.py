import pytest

from agent import Event, Scheduler, extract_details


@pytest.mark.parametrize("message,expected", [
    ("My fridge isn't cooling, near the main gate, at 4 pm",
     {"problem": "fridge isn't cooling", "landmark": "the main gate", "preferred_slot": "16:00"}),
    ("The washing machine is leaking, beside City Library, around 11 am",
     {"problem": "washing machine is leaking", "landmark": "City Library", "preferred_slot": "11:00"}),
    ("My fan stopped near the station at 9 am",
     {"problem": "fan stopped", "landmark": "the station", "preferred_slot": "09:00"}),
    ("The oven not heating, next to School, at 14:00",
     {"problem": "oven not heating", "landmark": "School", "preferred_slot": "14:00"}),
    ("मेरा फ्रिज ठंडा नहीं कर रहा है, मुख्य गेट के पास, शाम ४ बजे",
     {"problem": "फ्रिज ठंडा नहीं कर रहा है", "landmark": "मुख्य गेट", "preferred_slot": "16:00"}),
    ("पंखा बंद है, मंदिर के पास, सुबह 11 बजे",
     {"problem": "पंखा बंद है", "landmark": "मंदिर", "preferred_slot": "11:00"}),
    ("वॉशिंग मशीन लीक कर रही है, बस स्टॉप के पास, दोपहर 2 बजे",
     {"problem": "वॉशिंग मशीन लीक कर रही है", "landmark": "बस स्टॉप", "preferred_slot": "14:00"}),
])
def test_natural_sentences(message, expected):
    assert extract_details(message) == expected


@pytest.mark.parametrize("message", [
    "My fridge not cooling, near the gate, sometime after lunch maybe",
    "फ्रिज खराब है, मंदिर के पास, दोपहर के बाद शायद",
])
def test_unclear_time_does_not_book(message):
    assert extract_details(message)["preferred_slot"] == ""
    result = Scheduler().process(Event(visit_id=1, key="1", message=message))
    assert result["action"] == "handoff"


def test_natural_confirmation_through_graph():
    result = Scheduler().process(Event(
        visit_id=1, key="1", message="My fridge not cooling, near Main Gate, at 9 am"))
    assert result["action"] == "confirmed"
    assert result["details"]["preferred_slot"] == "09:00"


@pytest.mark.parametrize("message", [
    "My fridge not cooling, near Main Gate, at 9 am or 4 pm",
    "Problem: fridge not cooling; landmark: Main Gate; slot: 09:00 or 16:00",
    "फ्रिज ठंडा नहीं कर रहा है, मुख्य गेट के पास, सुबह 9 बजे या शाम 4 बजे",
    "Problem: fridge not cooling; landmark: Main Gate; slot: maybe 09:00",
])
def test_competing_or_uncertain_times_require_review(message):
    assert extract_details(message)["preferred_slot"] == ""
    assert Scheduler().process(Event(visit_id=1, key="1", message=message))["action"] == "handoff"

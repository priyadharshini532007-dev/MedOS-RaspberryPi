"""Registering a patient: the real-data model adds a note and leaves the priority alone."""
from medos import vitals_model


def test_note_is_added_without_changing_the_level(fresh_db, monkeypatch):
    from medos.scheduler import scheduler
    monkeypatch.setattr(vitals_model, "assess", lambda *_: {"probability": 0.9, "review": True})
    p = scheduler.register({"name": "T", "age": 30, "symptoms": "sore throat"}, dispatch=False)
    assert p["level"] == p["rules_level"] == "low"
    assert "Please check" in str(p["reasons"])

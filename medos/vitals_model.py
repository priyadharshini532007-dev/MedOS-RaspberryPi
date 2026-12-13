"""A second opinion from the vital signs, trained on real emergency-department visits.

Trained by ml/train_vitals.py on CDC NHAMCS data (United States). It estimates how likely a triage nurse
would have rated the visit urgent (levels 1-2 of 5) from age and vital signs alone. It is advisory only:
it adds a note asking staff to look, and never changes a priority. Plain Python, so it runs on the Pi.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import triage

MODEL_PATH = Path(__file__).resolve().parent / "models" / "vitals_urgency.json"
FIELDS = ("age", "temp", "pulse", "spo2", "bp_sys", "pain")
# Normal range of each field: distance outside it, on either side, is a feature of its own.
NORMAL = {"age": (5, 65), "temp": (97.0, 100.4), "pulse": (60, 100), "spo2": (95, 100),
          "bp_sys": (100, 140), "pain": (0, 6)}
# Values outside these are recording codes or mistakes and are treated as not measured.
PLAUSIBLE = {"age": (0, 120), "temp": (85.0, 110.0), "pulse": (20, 250), "spo2": (50, 100),
             "bp_sys": (50, 260), "pain": (0, 10)}

_model: Optional[Dict[str, Any]] = None


def clean(field: str, value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    low, high = PLAUSIBLE[field]
    return v if low <= v <= high else None


def features(values: Dict[str, Any]) -> List[float]:
    """For each field: measured?, value, how far below normal, how far above normal."""
    out: List[float] = []
    for field in FIELDS:
        v = clean(field, values.get(field))
        low, high = NORMAL[field]
        width = (high - low) or 1
        if v is None:
            out += [0.0, 0.0, 0.0, 0.0]
        else:
            out += [1.0, (v - low) / width, max(0.0, low - v) / width, max(0.0, v - high) / width]
    return out


def load() -> Optional[Dict[str, Any]]:
    global _model
    if _model is None and MODEL_PATH.exists():
        _model = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    return _model


def assess(age: Any, vitals: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """{"probability", "review"} or None when there is no model or fewer than two vital signs."""
    model = load()
    vitals = vitals or {}
    values = {k: vitals.get(k) for k in FIELDS if k != "age"}
    values["temp"] = triage.temp_to_f(vitals.get("temp"))
    if model is None or sum(clean(k, v) is not None for k, v in values.items()) < 2:
        return None
    values["age"] = age
    z = model["intercept"] + sum(w * x for w, x in zip(model["weights"], features(values)))
    p = 1.0 / (1.0 + math.exp(-z))
    return {"probability": round(p, 3), "review": p >= model["threshold"]}

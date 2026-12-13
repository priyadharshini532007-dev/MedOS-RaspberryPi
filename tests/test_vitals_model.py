"""The vital-sign model is advisory: it abstains on thin input and never changes a priority."""
from medos import vitals_model

SICK = {"temp": 103.5, "pulse": 128, "spo2": 90, "bp_sys": 88, "pain": 8}
WELL = {"temp": 98.4, "pulse": 76, "spo2": 99, "bp_sys": 118, "pain": 0}


def test_abstains_with_fewer_than_two_vitals():
    assert vitals_model.assess(30, {}) is None
    assert vitals_model.assess(30, {"pulse": 90}) is None


def test_abnormal_vitals_score_higher_than_normal():
    assert vitals_model.assess(70, SICK)["probability"] > vitals_model.assess(30, WELL)["probability"]
    assert vitals_model.assess(70, SICK)["review"]
    assert not vitals_model.assess(30, WELL)["review"]


def test_celsius_and_fahrenheit_agree():
    a = vitals_model.assess(40, {"temp": 39.0, "pulse": 100})
    b = vitals_model.assess(40, {"temp": 102.2, "pulse": 100})
    assert a == b


def test_impossible_values_count_as_not_measured():
    assert vitals_model.assess(40, {"pulse": 998, "spo2": -9}) is None


def test_features_have_a_fixed_width():
    assert len(vitals_model.features({})) == len(vitals_model.features(SICK)) == 24
    assert len(vitals_model.load()["weights"]) == 24

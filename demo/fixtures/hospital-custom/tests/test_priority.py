from hospital_custom.priority import ELDERLY_AGE_THRESHOLD, elderly_priority_rule


def test_elderly_patient_is_priority():
    assert elderly_priority_rule({"age": ELDERLY_AGE_THRESHOLD}) == (
        True,
        "老年患者优先",
    )
    assert elderly_priority_rule({"age": 80})[0] is True


def test_younger_patient_is_not_priority():
    assert elderly_priority_rule({"age": 64}) == (False, "")
    assert elderly_priority_rule({}) == (False, "")

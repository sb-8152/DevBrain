from registration_service.extensions import (
    PRIORITY_RULE_EXTENSION,
    clear_priority_rules,
    register_priority_rule,
)
from registration_service.service import create_appointment


def test_appointment_defaults_to_not_priority():
    clear_priority_rules()
    appointment = create_appointment(
        {"id": "p-1", "name": "测试患者"}, "张医生", "09:00"
    )
    assert appointment["priority"] is False
    assert appointment["priority_reason"] == ""


def test_registered_priority_rule_is_applied():
    clear_priority_rules()
    register_priority_rule(lambda patient: (patient.get("vip") is True, "vip"))
    appointment = create_appointment(
        {"id": "p-2", "name": "VIP", "vip": True}, "李医生", "10:00"
    )
    assert appointment["priority"] is True
    assert appointment["priority_reason"] == "vip"
    clear_priority_rules()


def test_extension_key_is_stable():
    assert PRIORITY_RULE_EXTENSION == "registration.priority_rule"

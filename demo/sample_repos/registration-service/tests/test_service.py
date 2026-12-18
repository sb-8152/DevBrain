from registration_service.service import create_appointment, get_appointment


def test_create_and_get_appointment():
    appointment = create_appointment(
        {"id": "p-1", "name": "测试患者"}, "张医生", "09:00"
    )
    assert appointment["status"] == "CONFIRMED"
    assert appointment["doctor"] == "张医生"
    assert appointment["slot"] == "09:00"
    assert get_appointment(appointment["id"]) == appointment

"""Appointment registration service."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

_appointments: dict[str, dict] = {}


def create_appointment(patient: dict, doctor: str, slot: str) -> dict:
    appointment = {
        "id": "APT-" + uuid4().hex[:8].upper(),
        "patient_id": patient.get("id", "unknown"),
        "patient_name": patient.get("name", ""),
        "doctor": doctor,
        "slot": slot,
        "status": "CONFIRMED",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _appointments[appointment["id"]] = appointment
    return appointment


def get_appointment(appointment_id: str) -> dict | None:
    return _appointments.get(appointment_id)


def list_appointments() -> list[dict]:
    return list(_appointments.values())

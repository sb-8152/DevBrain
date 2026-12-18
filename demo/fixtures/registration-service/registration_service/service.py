"""Appointment registration service."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from .extensions import evaluate_priority

_appointments: dict[str, dict] = {}


def create_appointment(patient: dict, doctor: str, slot: str) -> dict:
    priority, priority_reason = evaluate_priority(patient)
    appointment = {
        "id": "APT-" + uuid4().hex[:8].upper(),
        "patient_id": patient.get("id", "unknown"),
        "patient_name": patient.get("name", ""),
        "doctor": doctor,
        "slot": slot,
        "status": "CONFIRMED",
        "priority": priority,
        "priority_reason": priority_reason,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _appointments[appointment["id"]] = appointment
    return appointment


def get_appointment(appointment_id: str) -> dict | None:
    return _appointments.get(appointment_id)


def list_appointments() -> list[dict]:
    return list(_appointments.values())

export function formatAppointment(appointment) {
  const parts = [
    `${appointment.patient_name || "患者"} 预约 ${appointment.doctor || "医生"}`,
    appointment.slot || "",
  ];
  return parts.join(" · ").trim();
}

export function appointmentBadge(appointment) {
  return appointment.status === "CONFIRMED" ? "已确认" : appointment.status;
}

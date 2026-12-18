export function formatAppointment(appointment) {
  const parts = [
    `${appointment.patient_name || "患者"} 预约 ${appointment.doctor || "医生"}`,
    appointment.slot || "",
  ];
  const priority = priorityLabel(appointment);
  if (priority) {
    parts.push(priority);
  }
  return parts.join(" · ").trim();
}

export function appointmentBadge(appointment) {
  return appointment.status === "CONFIRMED" ? "已确认" : appointment.status;
}

export function priorityLabel(appointment) {
  if (!appointment.priority) {
    return "";
  }
  return appointment.priority_reason
    ? `优先：${appointment.priority_reason}`
    : "优先";
}

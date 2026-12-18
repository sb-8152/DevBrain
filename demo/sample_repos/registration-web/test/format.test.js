import test from "node:test";
import assert from "node:assert/strict";
import { formatAppointment, appointmentBadge } from "../src/format.js";

test("formatAppointment renders patient, doctor and slot", () => {
  const text = formatAppointment({
    patient_name: "测试患者",
    doctor: "张医生",
    slot: "09:00",
  });
  assert.match(text, /测试患者/);
  assert.match(text, /张医生/);
  assert.match(text, /09:00/);
});

test("appointmentBadge shows confirmed status", () => {
  assert.equal(appointmentBadge({ status: "CONFIRMED" }), "已确认");
});

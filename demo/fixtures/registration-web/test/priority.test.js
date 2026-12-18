import test from "node:test";
import assert from "node:assert/strict";
import { formatAppointment, priorityLabel } from "../src/format.js";

test("priorityLabel shows the priority reason", () => {
  assert.equal(
    priorityLabel({ priority: true, priority_reason: "老年患者优先" }),
    "优先：老年患者优先",
  );
});

test("priorityLabel is empty for normal appointments", () => {
  assert.equal(priorityLabel({ priority: false }), "");
});

test("formatAppointment includes priority information", () => {
  const text = formatAppointment({
    patient_name: "测试患者",
    doctor: "张医生",
    slot: "09:00",
    priority: true,
    priority_reason: "老年患者优先",
  });
  assert.match(text, /优先：老年患者优先/);
});

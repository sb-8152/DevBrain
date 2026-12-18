"""Deterministic offline fixtures for the bundled demo scenario.

The stub runtime deliberately implements only the bundled requirement RH-1001;
that keeps the offline demo honest instead of pretending a deterministic
template can design arbitrary requirements.
"""
from __future__ import annotations

from pathlib import Path

from . import config

DEMO_FEATURE_CODE = "RH-1001"
DEMO_FEATURE_TITLE = "预约挂号支持患者优先与示范医院老年优先扩展"
DEMO_FEATURE_DESCRIPTION = (
    "预约挂号默认功能需要：\n"
    "1) 挂号结果返回优先标识 priority 与优先原因 priority_reason；\n"
    "2) 挂号页面展示优先标识；\n"
    "3) 支持通过扩展点 registration.priority_rule 配置优先规则。\n"
    "示范医院希望通过定制应用实现“65 岁及以上老年患者优先”，平台基础能力包不做改动。"
)

HISTORICAL_REQUIREMENTS: list[dict[str, str]] = [
    {
        "code": "RH-0901",
        "title": "预约挂号支持患者标签显示",
        "description": (
            "在挂号结果与页面中展示患者标签（如慢病、复诊等）。标签由业务应用维护，"
            "不涉及医院定制规则。"
        ),
        "status": "ARCHIVED",
    },
    {
        "code": "RH-0902",
        "title": "预约挂号支持军人优先",
        "description": (
            "通过扩展点 registration.priority_rule 实现军人优先规则：患者标签为军人时"
            "标记为优先，并在挂号结果与页面展示优先原因。"
        ),
        "status": "ARCHIVED",
    },
    {
        "code": "RH-0903",
        "title": "预约挂号支持分时段预约",
        "description": (
            "号源按时间段拆分，支持患者选择具体时段，页面展示各时段剩余号源数量。"
        ),
        "status": "ARCHIVED",
    },
]


class StubUnsupportedError(RuntimeError):
    pass


def require_demo_feature(feature_code: str) -> None:
    if feature_code != DEMO_FEATURE_CODE:
        raise StubUnsupportedError(
            "The offline stub only implements the bundled demo requirement "
            f"{DEMO_FEATURE_CODE}. Configure a model-backed runtime for other requirements."
        )


# ---------------------------------------------------------------------------
# Stage 2: extraction
# ---------------------------------------------------------------------------
def stub_extraction(feature_code: str, similar_requirements: list[dict]) -> dict:
    require_demo_feature(feature_code)
    return {
        "summary": (
            "在预约挂号链路中引入优先标识与扩展点规则，并让示范医院通过定制应用实现"
            "65 岁及以上老年患者优先；平台基础能力包保持不变。"
        ),
        "function_type": "BUSINESS",
        "delivery_type": "CUSTOM",
        "affected_projects": [
            {
                "project_name": "registration-service",
                "reason": "挂号结果需要新增 priority / priority_reason，并调用 registration.priority_rule 扩展点。",
                "confidence": 0.97,
            },
            {
                "project_name": "registration-web",
                "reason": "挂号页面需要展示优先标识与优先原因。",
                "confidence": 0.92,
            },
            {
                "project_name": "hospital-custom",
                "reason": "示范医院的“65 岁及以上老年患者优先”属于定制逻辑，应通过扩展点实现。",
                "confidence": 0.95,
            },
        ],
        "interfaces": [
            {
                "name": "registration_service.service.create_appointment",
                "project": "registration-service",
                "impact": "返回的挂号对象新增 priority 布尔值与 priority_reason 文本。",
            },
            {
                "name": "registration.priority_rule",
                "project": "registration-service",
                "impact": "业务扩展点；规则函数接收患者字典，返回 (is_priority, reason)。",
            },
            {
                "name": "priorityLabel(appointment)",
                "project": "registration-web",
                "impact": "页面展示优先标识。",
            },
        ],
        "business_knowledge": [
            "BDP：平台应用提供基础能力，业务应用实现默认功能与扩展点，定制应用通过扩展点实现医院差异。",
            "扩展点 registration.priority_rule 的协议为 (patient) -> (is_priority, reason)。",
            "医院专属规则应留在定制工程 hospital-custom，业务工程只做通用能力与扩展点协议。",
            "platform-core 为基础能力包，本需求不应修改。",
        ],
        "similar_requirements": similar_requirements,
        "acceptance_criteria": [
            "挂号结果包含 priority 与 priority_reason 字段。",
            "65 岁及以上患者命中示范医院规则时 priority=true，priority_reason 非空。",
            "挂号页面能够展示优先标识与原因。",
            "扩展点 key 固定为 registration.priority_rule。",
            "平台工程 platform-core 不被修改。",
            "三个受影响工程各自的测试通过。",
        ],
        "open_questions": [],
        "risks": [
            "优先规则跨越业务工程与定制工程，需保持扩展点协议稳定。",
            "页面与业务服务对 priority_reason 的展示格式需一致。",
        ],
    }


# ---------------------------------------------------------------------------
# Stage 3: solution design
# ---------------------------------------------------------------------------
_OPTIONS = {
    "A": {
        "id": "A",
        "title": "完整交付：业务扩展点 + 页面标识 + 定制应用老年规则",
        "tradeoffs": (
            "一次交付完整需求，涉及 registration-service、registration-web、"
            "hospital-custom 三个工程；改动面稍大，但边界清晰。"
        ),
    },
    "B": {
        "id": "B",
        "title": "分阶段：先交付业务扩展点与页面标识，定制规则下个需求实现",
        "tradeoffs": (
            "本次只改 registration-service 与 registration-web，风险更低，但示范医院"
            "老年优先规则尚未生效，需要后续需求在 hospital-custom 补齐。"
        ),
    },
}


COMMON_DESIGN_A = """# 方案 A：完整交付优先标识与示范医院老年优先

## 目标

在预约挂号链路中引入优先标识与可扩展的优先规则，并让示范医院通过定制应用实现
“65 岁及以上老年患者优先”。

## 选型

采用 **方案 A**：业务工程只提供扩展点协议与字段透传，医院专属规则放在定制工程。

## 架构与边界

- `registration-service`（业务应用）：在 `create_appointment` 中调用
  `registration.priority_rule` 扩展点，返回 `priority` 与 `priority_reason`。
- `registration-web`（业务应用）：页面根据挂号结果展示优先标识。
- `hospital-custom`（定制应用）：实现老年患者优先规则，年龄阈值为 65。
- `platform-core`（平台应用）：只读参考，不修改。

## 接口契约

### 业务服务

`create_appointment(patient, doctor, slot)` 返回的挂号对象新增：

- `priority: bool`：是否优先。
- `priority_reason: str`：优先原因，未命中时为空字符串。

### 扩展点 registration.priority_rule

规则函数签名：

```python
def rule(patient: dict) -> tuple[bool, str]
```

业务应用聚合所有已注册规则，任意规则命中即返回优先；否则返回 `(False, "")`。

### 前端展示

`priorityLabel(appointment)` 在 `priority` 为真时返回 `优先：<原因>`；挂号信息
`formatAppointment` 将其拼接进展示文本。

## 数据与兼容性

不新增数据库表；挂号对象新增字段对现有调用方保持向后兼容（缺省为 `False` / `""`）。

## 交付配置

- `registration.priority.enabled`：启用优先标识展示。
- `registration.elderly_priority.age_threshold`：老年优先年龄阈值（默认 65）。

## 风险与缓解

- 跨工程契约变更：用 `tests/test_priority.py` 分别覆盖业务与定制侧行为。
- 定制逻辑越界：代码审查会检查业务工程是否硬编码医院专属规则。
"""

COMMON_DESIGN_B = """# 方案 B：分阶段交付（本次先透传与展示）

## 目标

先完成业务扩展点协议与页面优先标识展示，示范医院老年优先规则在下个需求交付。

## 本次范围

- `registration-service`：新增 `registration.priority_rule` 扩展点与挂号优先字段。
- `registration-web`：展示优先标识。
- 暂不修改 `hospital-custom`；没有定制规则时 `priority` 保持 `false`。
- 不修改 `platform-core`。

## 接口契约

与方案 A 一致：`priority`、`priority_reason` 字段以及
`registration.priority_rule` 规则协议 `(patient) -> (is_priority, reason)`。

## 后续

在下一个需求中由 `hospital-custom` 实现老年优先规则，并配置年龄阈值。

## 风险

- 本次需求尚未让示范医院的老年优先规则生效，需要交付侧确认分阶段验收。
"""


def stub_solution_design(
    feature_code: str, extraction: dict, preferred_option_id: str | None = None
) -> dict:
    require_demo_feature(feature_code)
    chosen = (preferred_option_id or "A").upper()
    if chosen not in _OPTIONS:
        raise StubUnsupportedError(
            f"Unknown design option {preferred_option_id!r}. Use A (complete) or B (phased)."
        )
    options = []
    for key, option in _OPTIONS.items():
        item = dict(option)
        item["recommended"] = key == chosen
        options.append(item)

    service_design = {
        "project_name": "registration-service",
        "change_type": "BUSINESS",
        "design_md": (
            "## registration-service\n\n"
            "- 在 `registration_service/extensions.py` 新增 `registration.priority_rule` "
            "扩展点协议与 `register_priority_rule` / `evaluate_priority`。\n"
            "- 在 `registration_service/service.py` 的 `create_appointment` 中调用扩展点，"
            "返回 `priority` 与 `priority_reason`。\n"
            "- 新增 `tests/test_priority.py`，覆盖默认非优先、规则命中优先与扩展点 key。\n"
        ),
        "expected_files": [
            "registration_service/extensions.py",
            "registration_service/service.py",
            "tests/test_priority.py",
        ],
        "summary": "新增优先扩展点与挂号优先字段，并补充测试。",
    }
    web_design = {
        "project_name": "registration-web",
        "change_type": "BUSINESS",
        "design_md": (
            "## registration-web\n\n"
            "- 在 `src/format.js` 新增 `priorityLabel(appointment)`，并在 "
            "`formatAppointment` 中展示优先标识。\n"
            "- 新增 `test/priority.test.js`，覆盖优先标识与普通挂号的展示。\n"
        ),
        "expected_files": ["src/format.js", "test/priority.test.js"],
        "summary": "页面展示优先标识与原因。",
    }
    custom_design = {
        "project_name": "hospital-custom",
        "change_type": "CUSTOM",
        "design_md": (
            "## hospital-custom\n\n"
            "- 新增 `hospital_custom/priority.py`，实现 `elderly_priority_rule`："
            "65 岁及以上返回 `(True, \"老年患者优先\")`，否则 `(False, \"\")`。\n"
            "- 新增 `tests/test_priority.py`，覆盖阈值 65、64 与缺失年龄。\n"
        ),
        "expected_files": [
            "hospital_custom/priority.py",
            "tests/test_priority.py",
        ],
        "summary": "以定制应用实现示范医院老年优先规则。",
    }

    project_designs = [service_design, web_design]
    required_config = [
        {
            "key": "registration.priority.enabled",
            "type": "boolean",
            "required": True,
            "description": "启用预约挂号优先标识展示。",
            "owner": "delivery",
        }
    ]
    if chosen == "A":
        project_designs.append(custom_design)
        required_config.append(
            {
                "key": "registration.elderly_priority.age_threshold",
                "type": "number",
                "required": True,
                "description": "示范医院老年患者优先的年龄阈值（默认 65）。",
                "owner": "delivery",
            }
        )

    return {
        "options": options,
        "function_type": extraction.get("function_type", "BUSINESS"),
        "delivery_type": extraction.get("delivery_type", "CUSTOM"),
        "common_design": COMMON_DESIGN_A if chosen == "A" else COMMON_DESIGN_B,
        "project_designs": project_designs,
        "required_config": required_config,
        "risks": [
            "业务工程与定制工程的扩展点协议需要保持一致。",
            "若选择分阶段方案，示范医院老年优先规则尚未生效，需要交付确认。",
        ],
        "test_notes": [
            "Python 工程使用 pytest，前端工程使用 node --test。",
            "重点验证扩展点命中、未命中、页面展示以及平台工程未改动。",
        ],
        "upstream_alerts": [],
    }


# ---------------------------------------------------------------------------
# Stage 4: code development
# ---------------------------------------------------------------------------
_FIXTURES_DIR = config.DEMO_DIR / "fixtures"
_FIXTURE_FILES: dict[str, list[str]] = {
    "registration-service": [
        "registration_service/extensions.py",
        "registration_service/service.py",
        "tests/test_priority.py",
    ],
    "registration-web": [
        "src/format.js",
        "test/priority.test.js",
    ],
    "hospital-custom": [
        "hospital_custom/priority.py",
        "tests/test_priority.py",
    ],
}
_FIXTURE_SUMMARIES: dict[str, str] = {
    "registration-service": "新增优先扩展点协议、挂号优先字段与测试。",
    "registration-web": "新增优先标识展示与前端测试。",
    "hospital-custom": "实现示范医院老年优先规则与测试。",
}
_FIXTURE_COMMITS: dict[str, str] = {
    "registration-service": "feat: add priority extension point and appointment priority fields",
    "registration-web": "feat: show priority badge on appointment",
    "hospital-custom": "feat: implement elderly priority rule",
}


def stub_code_dev(feature_code: str, design: dict) -> dict:
    require_demo_feature(feature_code)
    projects: list[dict] = []
    for project in design.get("project_designs") or []:
        name = project.get("project_name")
        if name not in _FIXTURE_FILES:
            raise StubUnsupportedError(
                f"The offline stub has no code fixture for project {name!r}."
            )
        edits = []
        for rel in _FIXTURE_FILES[name]:
            path = _FIXTURES_DIR / name / rel
            if not path.exists():
                raise StubUnsupportedError(f"Stub fixture file missing: {path}")
            edits.append({"path": rel, "content": path.read_text(encoding="utf-8")})
        projects.append(
            {
                "project_name": name,
                "edits": edits,
                "summary": _FIXTURE_SUMMARIES[name],
                "commit_message": _FIXTURE_COMMITS[name],
            }
        )
    if not projects:
        raise StubUnsupportedError("The solution design does not contain any target project.")
    return {
        "projects": projects,
        "notes": "Deterministic demo edits for RH-1001 generated by the offline stub runtime.",
    }


# ---------------------------------------------------------------------------
# Stage 6: test plan
# ---------------------------------------------------------------------------
def stub_test_plan(feature_code: str, design: dict) -> dict:
    require_demo_feature(feature_code)
    project_names = [p.get("project_name") for p in design.get("project_designs") or []]
    cases: list[dict] = [
        {
            "title": "未注册规则时挂号不标记优先",
            "project": "registration-service",
            "steps": ["清空优先规则", "调用 create_appointment", "检查返回字段"],
            "expected": "priority=false，priority_reason 为空字符串",
        },
        {
            "title": "注册规则命中时挂号标记优先",
            "project": "registration-service",
            "steps": ["注册一个命中规则", "调用 create_appointment", "检查返回字段"],
            "expected": "priority=true，priority_reason 为规则返回的原因",
        },
        {
            "title": "扩展点 key 与协议保持稳定",
            "project": "registration-service",
            "steps": ["读取 PRIORITY_RULE_EXTENSION", "检查规则函数协议"],
            "expected": "key 为 registration.priority_rule，返回 (bool, str)",
        },
        {
            "title": "页面展示优先标识",
            "project": "registration-web",
            "steps": ["构造 priority=true 的挂号对象", "调用 priorityLabel 与 formatAppointment"],
            "expected": "返回并展示“优先：老年患者优先”",
        },
        {
            "title": "普通挂号不展示优先",
            "project": "registration-web",
            "steps": ["构造 priority=false 的挂号对象", "调用 priorityLabel"],
            "expected": "返回空字符串",
        },
    ]
    if "hospital-custom" in project_names:
        cases.extend(
            [
                {
                    "title": "65 岁及以上老年患者优先",
                    "project": "hospital-custom",
                    "steps": ["构造 age=65 与 age=80 的患者", "调用 elderly_priority_rule"],
                    "expected": "返回 (True, 老年患者优先)",
                },
                {
                    "title": "64 岁及无年龄信息不触发优先",
                    "project": "hospital-custom",
                    "steps": ["构造 age=64 与空患者", "调用 elderly_priority_rule"],
                    "expected": "返回 (False, 空字符串)",
                },
            ]
        )
    else:
        cases.append(
            {
                "title": "定制规则是否在本期交付",
                "project": "hospital-custom",
                "steps": ["确认本次交付范围"],
                "expected": "本次不分阶段交付老年规则，需在下一个需求补齐",
            }
        )
    cases.append(
        {
            "title": "平台基础能力包回归",
            "project": "platform-core",
            "steps": ["运行 platform-core 测试", "检查 git 差异"],
            "expected": "测试通过且本次需求未修改 platform-core",
        }
    )

    lines = [
        "# 测试方案：预约挂号优先标识与老年优先扩展",
        "",
        "## 环境",
        "",
        "- 后端测试：pytest（在各自 Python 工程根目录运行）。",
        "- 前端测试：node --test（在 registration-web 根目录运行）。",
        "- 测试数据：使用患者字典与合成挂号数据，不涉及真实患者信息。",
        "",
        "## 范围",
        "",
        f"- 本次目标工程：{', '.join(project_names) if project_names else '无'}",
        "- 平台工程 platform-core 只做回归检查，不应被修改。",
        "",
        "## 测试用例",
        "",
    ]
    for idx, case in enumerate(cases, start=1):
        lines.append(f"### TC-{idx:02d} {case['title']}")
        lines.append("")
        lines.append(f"- 工程：{case['project']}")
        lines.append("- 步骤：")
        lines.extend(f"  {step}" for step in case["steps"]) if False else None
        for step in case["steps"]:
            lines.append(f"  1. {step}")
        lines.append(f"- 预期：{case['expected']}")
        lines.append("")
    lines.extend(
        [
            "## 风险",
            "",
            "- 跨工程扩展点协议变更，需要同时验证业务与定制侧。",
            "- 页面与业务返回字段需保持命名一致。",
        ]
    )
    return {
        "test_plan_md": "\n".join(lines),
        "cases": cases,
        "risks": [
            "跨工程扩展点协议变更，需要同时验证业务与定制侧。",
            "页面与业务返回字段需保持命名一致。",
        ],
    }

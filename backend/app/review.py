"""Deterministic code-review rules for the code-development output.

The hard rules answer the four questions from the product vision:
  1. Is the change out of scope?
  2. Were files changed outside the designed set?
  3. Is a business change touching a platform project?
  4. Is a custom change leaking into a business project?
plus test status and obvious secrets.
"""
from __future__ import annotations

import re
from typing import Any

RULES: list[dict[str, str]] = [
    {"id": "R1", "title": "改动范围", "description": "只修改方案目标工程，且工程在本大区产品树内"},
    {"id": "R2", "title": "预期文件", "description": "改动文件与方案预期文件一致，不遗漏、不越限"},
    {"id": "R3", "title": "业务 vs 平台", "description": "业务需求不应修改平台工程"},
    {"id": "R4", "title": "定制 vs 平台", "description": "医院专属逻辑应留在定制工程"},
    {"id": "R5", "title": "测试结果", "description": "各目标工程的测试通过"},
    {"id": "R6", "title": "安全", "description": "新增内容中不应出现硬编码密钥等明显安全问题"},
]

RULE_TITLE = {rule["id"]: rule["title"] for rule in RULES}

# R4 only looks for *code-like* hospital-specific logic in production files.
# A docstring or comment that merely explains the extension-point boundary is
# not a violation.
_CUSTOM_CODE_PATTERNS = [
    re.compile(r"(?:age|年龄).{0,40}(?:>=|>|<=|<)\s*(?:65|\d+)", re.IGNORECASE),
    re.compile(
        r"(?:elderly|老年|示范医院|hospital[-_ ]?custom)[\w-]*\s*(?:\(|=|:)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:if|elif|while|return)\b.{0,120}(?:elderly|老年|示范医院|hospital[-_ ]?custom)",
        re.IGNORECASE,
    ),
    re.compile(r"\b65\s*(?:岁|and above)\b", re.IGNORECASE),
    re.compile(r"(?:elderly|hospital)[a-z_]*\s*(?:=|:)\s*65\b", re.IGNORECASE),
    re.compile(r"(?:from|import)\s+[^\n]*hospital", re.IGNORECASE),
]
_COMMENT_PREFIXES = ("#", "//", "/*", "*", "*/", "<!--")
_TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec)(/|$)|\.(test|spec)\.[^/]+$|(^|/)(test|conftest)_.+\.py$|_test\.py$"
)
_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?:api[_-]?key|secret|password|passwd)\s*[:=]\s*[\"'][^\"']{8,}[\"']", re.IGNORECASE),
]


def _finding(
    rule: str,
    severity: str,
    message: str,
    *,
    project_name: str = "",
    file: str = "",
    source: str = "RULE",
) -> dict[str, Any]:
    return {
        "project_name": project_name,
        "rule": rule,
        "severity": severity,
        "message": message,
        "file": file,
        "line": None,
        "source": source,
    }


def added_lines(diff_text: str) -> dict[str, list[str]]:
    """Map new-side file paths to added lines in a unified diff."""
    result: dict[str, list[str]] = {}
    current = ""
    for line in (diff_text or "").splitlines():
        if line.startswith("diff --git "):
            current = ""
        elif line.startswith("+++ b/"):
            current = line[6:]
        elif line.startswith("+++ /dev/null"):
            current = ""
        elif line.startswith("+") and not line.startswith("+++"):
            result.setdefault(current, []).append(line[1:])
    return result


def build_hard_review(
    design: dict,
    code_dev: dict,
    *,
    branch_records: list[dict],
    tree_projects: dict[str, str],
) -> dict:
    """Compute R1-R6 against the recorded code-development artifact."""
    targets = {
        item.get("project_name"): item for item in design.get("project_designs") or []
    }
    code_projects = {
        item.get("project_name"): item for item in code_dev.get("projects") or []
    }
    findings: list[dict] = []

    # R1 - project scope and product tree membership
    for name in code_projects:
        if name not in targets:
            findings.append(
                _finding(
                    "R1",
                    "error",
                    f"工程 {name} 有代码改动，但不在方案目标工程中。",
                    project_name=name or "",
                )
            )
    for record in branch_records:
        name = record.get("project_name")
        if name not in targets:
            findings.append(
                _finding(
                    "R1",
                    "error",
                    f"存在方案之外的分支 {record.get('branch')}（工程 {name}）。",
                    project_name=name or "",
                )
            )
    for name in targets:
        if name not in tree_projects:
            findings.append(
                _finding(
                    "R1",
                    "error",
                    f"方案引用的工程 {name} 不在本大区产品树中。",
                    project_name=name or "",
                )
            )

    # R2 - expected files
    for name, target in targets.items():
        project = code_projects.get(name)
        actual = {f.get("path") for f in (project.get("changed_files") if project else []) or []}
        expected = set(target.get("expected_files") or [])
        for rel in sorted(expected - actual):
            findings.append(
                _finding(
                    "R2",
                    "error",
                    f"方案预期文件未改动：{rel}。",
                    project_name=name,
                    file=rel,
                )
            )
        for rel in sorted(actual - expected):
            findings.append(
                _finding(
                    "R2",
                    "error",
                    f"改动了方案预期之外的文件：{rel}。",
                    project_name=name,
                    file=rel,
                )
            )

    # R3 - business requirement touching a platform project
    if design.get("function_type") == "BUSINESS":
        for name, project in code_projects.items():
            if project.get("application_type") == "PLATFORM":
                findings.append(
                    _finding(
                        "R3",
                        "error",
                        f"这是一个业务功能，但修改了平台工程 {name}。",
                        project_name=name,
                    )
                )

    # R4 - custom logic leaking into a business project
    if design.get("delivery_type") == "CUSTOM":
        for name, project in code_projects.items():
            if project.get("application_type") != "BUSINESS":
                continue
            for file, lines in added_lines(project.get("diff") or "").items():
                # Test data may legitimately mention hospital-specific words;
                # production code in a business project must not embed them.
                if _TEST_PATH_RE.search(file):
                    continue
                hits = []
                for line in lines:
                    stripped = line.strip()
                    if not stripped or stripped.startswith(_COMMENT_PREFIXES):
                        continue
                    if any(pattern.search(line) for pattern in _CUSTOM_CODE_PATTERNS):
                        hits.append(stripped)
                if hits:
                    findings.append(
                        _finding(
                            "R4",
                            "error",
                            "业务工程中出现了医院专属逻辑代码："
                            + " | ".join(hits[:3]),
                            project_name=name,
                            file=file,
                        )
                    )

    # R5 - tests
    for name in targets:
        project = code_projects.get(name)
        tests = (project or {}).get("tests")
        if not project:
            findings.append(
                _finding(
                    "R5",
                    "error",
                    f"工程 {name} 没有代码研发结果，无法确认测试。",
                    project_name=name,
                )
            )
        elif not tests:
            findings.append(
                _finding(
                    "R5",
                    "error",
                    f"工程 {name} 未记录测试结果。",
                    project_name=name,
                )
            )
        elif tests.get("status") != "PASSED":
            findings.append(
                _finding(
                    "R5",
                    "error",
                    f"工程 {name} 的测试失败：{tests.get('command') or ''}"
                    f"（exit={tests.get('exit_code')}）。",
                    project_name=name,
                )
            )

    # R6 - obvious secrets in added lines
    for name, project in code_projects.items():
        for file, lines in added_lines(project.get("diff") or "").items():
            for line in lines:
                for pattern in _SECRET_PATTERNS:
                    if pattern.search(line):
                        findings.append(
                            _finding(
                                "R6",
                                "error",
                                "新增内容疑似包含硬编码密钥或私钥，请立即移除并轮换。",
                                project_name=name,
                                file=file,
                            )
                        )
                        break
                else:
                    continue
                break

    upstream_alerts: list[str] = []
    for name, target in targets.items():
        project = code_projects.get(name)
        if project and not project.get("changed_files"):
            upstream_alerts.append(
                f"方案要求改动工程 {name}，但该工程没有实际变更，建议重新执行代码研发。"
            )

    projects: list[dict] = []
    for name, target in targets.items():
        project = code_projects.get(name) or {}
        projects.append(
            {
                "project_name": name,
                "application_type": project.get("application_type")
                or tree_projects.get(name, ""),
                "in_design": True,
                "branch": project.get("branch", ""),
                "base_commit": project.get("base_commit", ""),
                "head_commit": project.get("head_commit", ""),
                "changed_files": project.get("changed_files") or [],
                "expected_files": target.get("expected_files") or [],
                "tests": project.get("tests"),
                "findings": [],
            }
        )
    for name, project in code_projects.items():
        if name in targets:
            continue
        projects.append(
            {
                "project_name": name,
                "application_type": project.get("application_type")
                or tree_projects.get(name, ""),
                "in_design": False,
                "branch": project.get("branch", ""),
                "base_commit": project.get("base_commit", ""),
                "head_commit": project.get("head_commit", ""),
                "changed_files": project.get("changed_files") or [],
                "expected_files": [],
                "tests": project.get("tests"),
                "findings": [],
            }
        )

    return {
        "findings": findings,
        "projects": projects,
        "upstream_alerts": upstream_alerts,
        "checks": _checks(design, findings),
        "rule_set": RULES,
        "generated_by": "deterministic-rules",
    }


def _checks(design: dict, findings: list[dict]) -> list[dict]:
    checks: list[dict] = []
    for rule in RULES:
        rule_id = rule["id"]
        if rule_id == "R4" and design.get("delivery_type") != "CUSTOM":
            checks.append(
                {
                    "id": rule_id,
                    "title": rule["title"],
                    "status": "SKIPPED",
                    "findings": 0,
                }
            )
            continue
        own = [f for f in findings if f.get("rule") == rule_id]
        if any(f.get("severity") == "error" for f in own):
            status = "FAIL"
        elif own:
            status = "WARN"
        else:
            status = "PASS"
        checks.append(
            {
                "id": rule_id,
                "title": rule["title"],
                "status": status,
                "findings": len(own),
            }
        )
    return checks


def finalize_review(
    base: dict,
    *,
    model_findings: list[dict] | None = None,
    model_summary: str = "",
    feature_title: str = "",
    parallel_review: dict | None = None,
) -> tuple[dict, str]:
    findings = list(base.get("findings") or [])
    for item in model_findings or []:
        message = (item.get("message") or "").strip()
        if not message:
            continue
        severity = item.get("severity") or "warning"
        if severity == "error":
            # Model advice is advisory; hard-rule errors are the blockers.
            severity = "warning"
        findings.append(
            {
                "project_name": item.get("project_name") or "",
                "rule": "MODEL_REVIEW",
                "severity": severity,
                "message": message,
                "file": item.get("file") or "",
                "line": item.get("line"),
                "source": "MODEL",
                "agent": item.get("agent") or "",
            }
        )
    base["findings"] = findings
    base["model_summary"] = model_summary
    if parallel_review is not None:
        base["parallel_review"] = parallel_review
    checks = _checks(
        {"delivery_type": _delivery_type_from_checks(base.get("checks") or [])}, findings
    )
    base["checks"] = checks
    blocking = [
        f for f in findings if f.get("severity") == "error" and f.get("source") != "MODEL"
    ]
    notable = [f for f in findings if f not in blocking]
    if blocking:
        overall = "FAIL"
        summary = f"发现 {len(blocking)} 个阻塞问题，建议修复后重新执行代码研发与审查。"
    elif notable:
        overall = "WARN"
        summary = f"规则审查未发现阻塞问题，但有 {len(notable)} 条提示需要关注。"
    else:
        overall = "PASS"
        summary = "规则审查通过：未发现改动越限、越界、测试失败或明显安全问题。"
    base["overall"] = overall
    base["summary"] = summary
    base["blocking_count"] = len(blocking)

    # Per-project findings for the UI.
    for project in base.get("projects") or []:
        name = project.get("project_name")
        project["findings"] = [f for f in findings if f.get("project_name") == name]

    base["content_md"] = render_review_markdown(base, feature_title)
    return base, base["content_md"]


def _review_finding_label(finding: dict) -> str:
    label = "规则" if finding.get("source") != "MODEL" else "模型建议"
    agent = finding.get("agent")
    if agent:
        label = f"{label}·{agent}"
    return label


def _delivery_type_from_checks(checks: list[dict]) -> str:
    for check in checks:
        if check.get("id") == "R4":
            return "PLATFORM" if check.get("status") == "SKIPPED" else "CUSTOM"
    return "CUSTOM"


def render_review_markdown(review: dict, feature_title: str = "") -> str:
    lines: list[str] = []
    if feature_title:
        lines.append(f"# 代码审查报告：{feature_title}")
    else:
        lines.append("# 代码审查报告")
    lines.append("")
    lines.append(f"**总体结论：{review.get('overall', '')}** — {review.get('summary', '')}")
    lines.append("")
    lines.append("## 规则检查")
    lines.append("")
    lines.append("| 规则 | 检查 | 状态 | 问题数 |")
    lines.append("|---|---|---|---|")
    for check in review.get("checks") or []:
        lines.append(
            f"| {check.get('id')} | {check.get('title')} | {check.get('status')} | "
            f"{check.get('findings', 0)} |"
        )
    parallel = review.get("parallel_review") or {}
    if parallel.get("agents"):
        lines.append("")
        lines.append("## LangGraph 并行 Review 子图")
        lines.append("")
        lines.append(
            "Reviewer（逻辑）、Security（安全）、Style（规范）并行审查，"
            "由 Supervisor 合并、去重和裁决。"
        )
        for agent in parallel.get("agents") or []:
            lines.append("")
            lines.append(
                f"### {agent.get('title') or agent.get('id')} "
                f"[{agent.get('status') or 'UNKNOWN'}]"
            )
            lines.append("")
            if agent.get("summary"):
                lines.append(str(agent["summary"]))
            for finding in agent.get("findings") or []:
                lines.append(
                    f"- [{finding.get('severity')}] {finding.get('message')}"
                    f"{'（' + finding.get('file') + '）' if finding.get('file') else ''}"
                )
            if agent.get("error"):
                lines.append(f"- 未完成：{agent.get('error')}")
    lines.append("")
    lines.append("## 分工程结果")
    lines.append("")
    for project in review.get("projects") or []:
        findings = project.get("findings") or []
        status = "通过" if not findings else f"{len(findings)} 个问题"
        lines.append(
            f"- **{project.get('project_name')}**（{project.get('application_type') or '未知'}，"
            f"设计内={'是' if project.get('in_design') else '否'}）：{status}"
        )
        if project.get("branch"):
            lines.append(f"  - 分支：`{project.get('branch')}`")
        if project.get("changed_files") is not None:
            files = ", ".join(
                f.get("path", "") for f in (project.get("changed_files") or [])
            )
            lines.append(f"  - 改动文件：{files or '（无）'}")
        tests = project.get("tests")
        if tests:
            lines.append(
                f"  - 测试：{tests.get('status')}（{tests.get('command') or ''}，"
                f"exit={tests.get('exit_code')}）"
            )
        for finding in findings:
            label = _review_finding_label(finding)
            lines.append(
                f"  - [{finding.get('severity')}] {finding.get('rule')}（{label}）"
                f"{' ' + finding.get('file') if finding.get('file') else ''}："
                f"{finding.get('message')}"
            )
    lines.append("")
    lines.append("## 总体问题")
    lines.append("")
    findings = review.get("findings") or []
    if not findings:
        lines.append("未发现问题。")
    for finding in findings:
        label = _review_finding_label(finding)
        project = finding.get("project_name") or "总体"
        lines.append(
            f"- **{project}** [{finding.get('severity')}] {finding.get('rule')}（{label}）："
            f"{finding.get('message')}"
        )
    if review.get("model_summary"):
        lines.append("")
        lines.append("## 模型审查摘要")
        lines.append("")
        lines.append(review["model_summary"])
    alerts = review.get("upstream_alerts") or []
    if alerts:
        lines.append("")
        lines.append("## 上游提示")
        lines.append("")
        for alert in alerts:
            lines.append(f"- {alert}")
    lines.append("")
    return "\n".join(lines)

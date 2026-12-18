"""Shared enums and stage metadata."""
from __future__ import annotations

from enum import StrEnum


class SpaceKind(StrEnum):
    DELIVERY = "DELIVERY"
    RD = "RD"


class Role(StrEnum):
    DELIVERY = "DELIVERY"
    ENGINEER = "ENGINEER"


class ApplicationType(StrEnum):
    PLATFORM = "PLATFORM"
    BUSINESS = "BUSINESS"
    CUSTOM = "CUSTOM"


class Stage(StrEnum):
    REQUIREMENT_DESCRIPTION = "REQUIREMENT_DESCRIPTION"
    REQUIREMENT_EXTRACTION = "REQUIREMENT_EXTRACTION"
    SOLUTION_DESIGN = "SOLUTION_DESIGN"
    CODE_DEVELOPMENT = "CODE_DEVELOPMENT"
    CODE_REVIEW = "CODE_REVIEW"
    TEST_PLAN = "TEST_PLAN"
    DEPLOYMENT_VERIFICATION = "DEPLOYMENT_VERIFICATION"


STAGES: tuple[Stage, ...] = (
    Stage.REQUIREMENT_DESCRIPTION,
    Stage.REQUIREMENT_EXTRACTION,
    Stage.SOLUTION_DESIGN,
    Stage.CODE_DEVELOPMENT,
    Stage.CODE_REVIEW,
    Stage.TEST_PLAN,
    Stage.DEPLOYMENT_VERIFICATION,
)

STAGE_ORDER: dict[Stage, int] = {stage: index + 1 for index, stage in enumerate(STAGES)}

STAGE_TITLES: dict[Stage, str] = {
    Stage.REQUIREMENT_DESCRIPTION: "需求描述",
    Stage.REQUIREMENT_EXTRACTION: "需求提取",
    Stage.SOLUTION_DESIGN: "方案设计",
    Stage.CODE_DEVELOPMENT: "代码研发",
    Stage.CODE_REVIEW: "代码审查",
    Stage.TEST_PLAN: "测试方案",
    Stage.DEPLOYMENT_VERIFICATION: "部署验证",
}

STAGE_DESCRIPTIONS: dict[Stage, str] = {
    Stage.REQUIREMENT_DESCRIPTION: "交付在需求平台写清目标、范围与验收标准。",
    Stage.REQUIREMENT_EXTRACTION: "结合产品树、代码与业务知识，识别工程、接口和相似需求。",
    Stage.SOLUTION_DESIGN: "拆分工程，形成共同方案、各工程方案与交付配置项。",
    Stage.CODE_DEVELOPMENT: "按工程拉分支、修改代码、提交并自动推送。",
    Stage.CODE_REVIEW: "按工程及总体两个层面检查范围、BDP 边界、改动与测试结果。",
    Stage.TEST_PLAN: "生成测试范围、用例、数据与预期结果。",
    Stage.DEPLOYMENT_VERIFICATION: "部署到测试环境并执行冒烟验证（V1 为模拟环境）。",
}

STAGE_OWNER_SPACE: dict[Stage, SpaceKind] = {
    stage: (
        SpaceKind.DELIVERY
        if stage in (Stage.REQUIREMENT_DESCRIPTION, Stage.REQUIREMENT_EXTRACTION)
        else SpaceKind.RD
    )
    for stage in STAGES
}

# Stages that normally make an LLM call in the native runtime.
LLM_STAGES: tuple[Stage, ...] = (
    Stage.REQUIREMENT_EXTRACTION,
    Stage.SOLUTION_DESIGN,
    Stage.CODE_DEVELOPMENT,
    Stage.CODE_REVIEW,
    Stage.TEST_PLAN,
)


class RunStatus(StrEnum):
    RUNNING = "RUNNING"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    STALE = "STALE"


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    STALE = "STALE"


class FeatureStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    ARCHIVED = "ARCHIVED"


class InstanceStatus(StrEnum):
    ACTIVE = "ACTIVE"
    WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
    COMPLETED = "COMPLETED"


class TokenSource(StrEnum):
    API = "api"
    ESTIMATED = "estimated"
    UNAVAILABLE = "unavailable"
    NOT_APPLICABLE = "not_applicable"

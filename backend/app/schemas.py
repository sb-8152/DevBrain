"""Pydantic schemas: stage contracts and API request bodies."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


# ---------------------------------------------------------------------------
# Stage output contracts
# ---------------------------------------------------------------------------
class ProjectRef(StrictModel):
    project_name: str
    reason: str = ""
    confidence: float = 0.0


class InterfaceRef(StrictModel):
    name: str
    project: str = ""
    impact: str = ""


class SimilarRequirement(StrictModel):
    feature_code: str
    title: str
    similarity: float = 0.0
    snippet: str = ""


class ExtractionOutput(StrictModel):
    summary: str = ""
    function_type: Literal["BUSINESS", "PLATFORM"] = "BUSINESS"
    delivery_type: Literal["CUSTOM", "PLATFORM"] = "CUSTOM"
    affected_projects: list[ProjectRef] = Field(default_factory=list)
    interfaces: list[InterfaceRef] = Field(default_factory=list)
    business_knowledge: list[str] = Field(default_factory=list)
    similar_requirements: list[SimilarRequirement] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class DesignOption(StrictModel):
    id: str
    title: str
    tradeoffs: str = ""
    recommended: bool = False


class RequiredConfig(StrictModel):
    key: str
    type: str = "string"
    required: bool = True
    description: str = ""
    owner: str = "delivery"


class ProjectDesign(StrictModel):
    project_name: str
    change_type: Literal["BUSINESS", "PLATFORM", "CUSTOM"] = "BUSINESS"
    design_md: str = ""
    expected_files: list[str] = Field(default_factory=list)
    summary: str = ""


class SolutionDesignOutput(StrictModel):
    options: list[DesignOption] = Field(default_factory=list)
    function_type: Literal["BUSINESS", "PLATFORM"] = "BUSINESS"
    delivery_type: Literal["CUSTOM", "PLATFORM"] = "CUSTOM"
    common_design: str = ""
    project_designs: list[ProjectDesign] = Field(default_factory=list)
    required_config: list[RequiredConfig] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    test_notes: list[str] = Field(default_factory=list)
    upstream_alerts: list[str] = Field(default_factory=list)


class FileEdit(StrictModel):
    path: str
    content: str


class CodeProjectPlan(StrictModel):
    project_name: str
    edits: list[FileEdit] = Field(default_factory=list)
    summary: str = ""
    commit_message: str = ""


class CodeDevOutput(StrictModel):
    projects: list[CodeProjectPlan] = Field(default_factory=list)
    notes: str = ""


class AutoFixOutput(StrictModel):
    summary: str = ""
    edits: list[FileEdit] = Field(default_factory=list)


class ReviewFinding(StrictModel):
    project_name: str = ""
    rule: str = ""
    severity: Literal["error", "warning", "info", "suggestion"] = "warning"
    message: str = ""
    file: str = ""
    line: int | None = None
    source: str = "RULE"
    agent: str = ""


class ReviewModelOutput(StrictModel):
    findings: list[ReviewFinding] = Field(default_factory=list)
    summary: str = ""


class TestCase(StrictModel):
    title: str
    project: str = ""
    steps: list[str] = Field(default_factory=list)
    expected: str = ""


class TestPlanOutput(StrictModel):
    test_plan_md: str = ""
    cases: list[TestCase] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API request bodies
# ---------------------------------------------------------------------------
class ProductReferenceInput(BaseModel):
    ref_type: Literal["APPLICATION", "PROJECT", "EXTENSION_POINT"]
    ref_id: int


class FeatureCreate(BaseModel):
    title: str
    description: str = ""
    code: str | None = None
    product_refs: list[ProductReferenceInput] = Field(default_factory=list)


class RequirementDescriptionUpdate(BaseModel):
    content: str


class StageRunRequest(BaseModel):
    runtime_key: str | None = None
    model_key: str | None = None
    content: str | None = None
    feedback: str | None = None
    preferred_option_id: str | None = None


class ConfirmRequest(BaseModel):
    selected_option: str | None = None
    comment: str | None = None


class RejectRequest(BaseModel):
    comment: str


class RuntimeModelSetting(BaseModel):
    runtime_key: str
    model_key: str | None = None


class InstanceSettingsUpdate(BaseModel):
    runtime_key: str | None = None
    model_key: str | None = None


class FeaturePatch(BaseModel):
    title: str | None = None
    description: str | None = None
    product_refs: list[ProductReferenceInput] | None = None


class ApplicationCreate(BaseModel):
    name: str
    type: Literal["PLATFORM", "BUSINESS", "CUSTOM"]
    description: str = ""
    sort_order: int = 0


class ApplicationUpdate(BaseModel):
    name: str | None = None
    type: Literal["PLATFORM", "BUSINESS", "CUSTOM"] | None = None
    description: str | None = None
    sort_order: int | None = None


class ProjectCreate(BaseModel):
    application_id: int
    name: str
    description: str = ""
    language: str = "python"
    test_command: str = ""
    default_branch: str = "main"


class ProjectUpdate(BaseModel):
    description: str | None = None
    language: str | None = None
    test_command: str | None = None
    default_branch: str | None = None


class ExtensionPointCreate(BaseModel):
    application_id: int
    key: str
    description: str = ""


class ExtensionPointUpdate(BaseModel):
    key: str | None = None
    description: str | None = None


class DependencyCreate(BaseModel):
    source_application_id: int
    target_application_id: int
    kind: str = "DEPENDS_ON"


class KnowledgeEntryCreate(BaseModel):
    title: str
    content: str
    kind: Literal["BUSINESS_DOC", "MANUAL"] = "BUSINESS_DOC"


class KnowledgeEntryUpdate(BaseModel):
    title: str | None = None
    content: str | None = None
    kind: Literal["BUSINESS_DOC", "MANUAL"] | None = None

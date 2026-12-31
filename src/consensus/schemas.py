"""Structured output schemas for the shared Blackboard protocol."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

Severity = Literal["critical", "high", "medium", "low", "info"]
Category = Literal[
    "bug",
    "security",
    "architecture",
    "performance",
    "maintainability",
    "missing_feature",
    "placeholder_mock",
    "incomplete_impl",
    "gray_area",
    "improvement",
]
CritiqueStance = Literal[
    "AGREE",
    "PARTIALLY_AGREE",
    "DISAGREE",
    "SUGGEST_REVISION",
]
DefenseResolution = Literal[
    "ACCEPTED",
    "REVISED",
    "DEFENDED_WITH_EVIDENCE",
]


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str
    line_range: str
    snippet_or_symbol: str


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    severity: Severity
    category: Category
    description: str
    evidence: list[Evidence]
    impact: str
    root_cause: str = ""
    suggested_fix: str = ""


class Round1Output(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    findings: list[Finding]
    open_questions: list[str]


class CritiqueItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_agent: str
    target_finding_id: str
    stance: CritiqueStance
    rationale: str
    evidence: list[Evidence]


class Round2Output(BaseModel):
    model_config = ConfigDict(extra="forbid")

    critiques: list[CritiqueItem]
    newly_discovered_findings: list[Finding]


class DefenseItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_agent: str
    finding_id: str
    resolution: DefenseResolution
    response: str
    evidence: list[Evidence]


class RevisionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    responses: list[DefenseItem]
    updated_findings: list[Finding]
    ready_for_consensus: bool
    unresolved_items: list[str]


# --- Phase 1 Consolidated Report ---


class ConsensusFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    severity: Severity
    category: Category
    description: str
    evidence: list[Evidence]
    impact: str
    root_cause: str = ""
    suggested_fix: str = ""
    agreed_by: list[str]
    source_finding_ids: list[str]


class ConsensusReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executive_summary: str
    agreed_findings: list[ConsensusFinding]
    unresolved_disagreements: list[str]
    open_questions: list[str]
    contributing_agents: list[str]


# --- Phase 2 Solution & Implementation Plan ---


class PlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    order: int
    title: str
    target_files: list[str]
    rationale: str
    exact_changes: str
    dependencies: list[str]
    verification: str
    rollback_note: str


class PlanRound1Output(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    steps: list[PlanStep]
    risks: list[str]
    verification_strategy: str


class PlanCritiqueItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_agent: str
    target_step_id: str
    stance: CritiqueStance
    rationale: str
    suggested_change: str


class PlanRound2Output(BaseModel):
    model_config = ConfigDict(extra="forbid")

    critiques: list[PlanCritiqueItem]
    missing_steps: list[PlanStep]


class PlanDefenseItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_agent: str
    step_id: str
    resolution: DefenseResolution
    response: str


class PlanRevisionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    responses: list[PlanDefenseItem]
    updated_steps: list[PlanStep]
    ready_for_consensus: bool
    unresolved_items: list[str]


class FinalImplementationPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    steps: list[PlanStep]
    risks_and_mitigations: list[str]
    verification_checklist: list[str]
    rollback_plan: str
    agreed_by: list[str]


# --- Disagreement Resolution / Hybrid Alternative Synthesis ---


class AlternativeOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    description: str
    pros: list[str]
    cons: list[str]
    recommended: bool


class DisagreementSynthesisItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic_id: str
    topic_title: str
    conflicting_positions_summary: str
    hybrid_alternatives: list[AlternativeOption]
    recommended_synthesis: str
    rationale: str


class DisagreementResolutionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolutions: list[DisagreementSynthesisItem]
    ready_for_consensus: bool
    remaining_blockers: list[str]


class SynthesisSignoffOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool
    revision_requests: list[str]
    praise_or_confirmed_points: list[str]
    summary: str


# --- Phase 3: Collaborative Project Playbook (Tasks, Checklists, Tech, Workflows, Rules, Skills) ---


class PlaybookTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    priority: Severity
    phase_group: str
    description: str
    acceptance_criteria: list[str]
    depends_on: list[str]
    estimated_effort: str


class PlaybookChecklistGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    items: list[str]


class PlaybookTechItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    category: str
    purpose: str
    version_or_constraint: str
    rationale: str


class PlaybookWorkflow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    when_to_use: str
    steps: list[str]


class PlaybookRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    rule: str
    rationale: str
    enforcement: str


class PlaybookSkill(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    slug: str
    name: str
    trigger_when: str
    purpose: str
    key_instructions: list[str]
    skill_md_draft: str


class PlaybookRound1Output(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    task_list: list[PlaybookTask]
    checklists: list[PlaybookChecklistGroup]
    tech_stack: list[PlaybookTechItem]
    project_workflows: list[PlaybookWorkflow]
    project_rules: list[PlaybookRule]
    recommended_skills: list[PlaybookSkill]


class PlaybookCritiqueItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_agent: str
    target_item_id: str
    stance: CritiqueStance
    rationale: str
    suggested_change: str


class PlaybookRound2Output(BaseModel):
    model_config = ConfigDict(extra="forbid")

    critiques: list[PlaybookCritiqueItem]
    missing_tasks: list[PlaybookTask]
    missing_rules: list[PlaybookRule]
    missing_skills: list[PlaybookSkill]


class PlaybookDefenseItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_agent: str
    item_id: str
    resolution: DefenseResolution
    response: str


class PlaybookRevisionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    responses: list[PlaybookDefenseItem]
    updated_task_list: list[PlaybookTask]
    updated_checklists: list[PlaybookChecklistGroup]
    updated_tech_stack: list[PlaybookTechItem]
    updated_workflows: list[PlaybookWorkflow]
    updated_rules: list[PlaybookRule]
    updated_skills: list[PlaybookSkill]
    ready_for_consensus: bool
    unresolved_items: list[str]


class FinalProjectPlaybook(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    task_list: list[PlaybookTask]
    checklists: list[PlaybookChecklistGroup]
    tech_stack: list[PlaybookTechItem]
    project_workflows: list[PlaybookWorkflow]
    project_rules: list[PlaybookRule]
    recommended_skills: list[PlaybookSkill]
    agreed_by: list[str]


def _normalize_strict_schema(node: Any) -> Any:
    """Recursively enforce strict JSON Schema rules on every object node."""
    if isinstance(node, list):
        return [_normalize_strict_schema(item) for item in node]
    if not isinstance(node, dict):
        return node

    result = {k: _normalize_strict_schema(v) for k, v in node.items()}

    if result.get("type") == "object" or "properties" in result:
        props = result.get("properties", {})
        if isinstance(props, dict):
            result["required"] = list(props.keys())
        result["additionalProperties"] = False

    return result


def export_strict_json_schema(model_cls: type[BaseModel]) -> dict[str, Any]:
    """Export a strict JSON Schema compatible with Claude, Codex, and agy CLIs."""
    raw = deepcopy(model_cls.model_json_schema())
    return _normalize_strict_schema(raw)

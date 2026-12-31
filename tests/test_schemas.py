"""Unit tests for Blackboard schemas, strict JSON Schema export, and neutral prompts."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from consensus.prompts import (
    build_disagreement_resolution_system_prompt,
    build_disagreement_resolution_user_prompt,
    build_plan_revision_system_prompt,
    build_plan_revision_user_prompt,
    build_plan_round1_system_prompt,
    build_plan_round1_user_prompt,
    build_plan_round2_system_prompt,
    build_plan_round2_user_prompt,
    build_plan_synthesis_system_prompt,
    build_plan_synthesis_user_prompt,
    build_report_synthesis_system_prompt,
    build_report_synthesis_user_prompt,
    build_revision_system_prompt,
    build_revision_user_prompt,
    build_round1_system_prompt,
    build_round1_user_prompt,
    build_round2_system_prompt,
    build_round2_user_prompt,
)
from consensus.schemas import (
    ConsensusReport,
    DisagreementResolutionOutput,
    FinalImplementationPlan,
    PlanRevisionOutput,
    PlanRound1Output,
    PlanRound2Output,
    RevisionOutput,
    Round1Output,
    Round2Output,
    export_strict_json_schema,
)

FORBIDDEN_BRANDS = ["claude", "codex", "chatgpt", "openai", "anthropic", "antigravity", "gemini"]


def _assert_all_objects_strict(node: object, path: str = "$") -> None:
    if isinstance(node, list):
        for idx, item in enumerate(node):
            _assert_all_objects_strict(item, f"{path}[{idx}]")
        return
    if not isinstance(node, dict):
        return

    if node.get("type") == "object" or "properties" in node:
        assert node.get("additionalProperties") is False, f"{path} missing additionalProperties: false"
        props = node.get("properties", {})
        if isinstance(props, dict):
            assert set(node.get("required", [])) == set(props.keys()), (
                f"{path} required keys do not match properties"
            )

    for key, val in node.items():
        _assert_all_objects_strict(val, f"{path}.{key}")


@pytest.mark.parametrize(
    "model_cls",
    [
        Round1Output,
        Round2Output,
        RevisionOutput,
        ConsensusReport,
        PlanRound1Output,
        PlanRound2Output,
        PlanRevisionOutput,
        FinalImplementationPlan,
        DisagreementResolutionOutput,
    ],
)
def test_export_strict_json_schema_is_fully_strict(model_cls) -> None:
    schema = export_strict_json_schema(model_cls)
    assert schema["type"] == "object"
    _assert_all_objects_strict(schema)


def test_round1_output_validation_and_extra_forbid() -> None:
    payload = {
        "summary": "Found two issues.",
        "findings": [
            {
                "id": "ATLAS-01",
                "title": "SQL injection",
                "severity": "critical",
                "category": "security",
                "description": "User input interpolated directly into SQL string.",
                "evidence": [
                    {
                        "file_path": "app.py",
                        "line_range": "10-13",
                        "snippet_or_symbol": "find_user_by_name",
                    }
                ],
                "impact": "Arbitrary SQL execution.",
            }
        ],
        "open_questions": ["Are usernames sanitized upstream?"],
    }
    parsed = Round1Output.model_validate(payload)
    assert parsed.findings[0].id == "ATLAS-01"

    bad = dict(payload, unexpected="nope")
    with pytest.raises(ValidationError):
        Round1Output.model_validate(bad)


def test_round2_and_revision_validation() -> None:
    r2 = Round2Output.model_validate(
        {
            "critiques": [
                {
                    "target_agent": "Nova",
                    "target_finding_id": "NOVA-01",
                    "stance": "AGREE",
                    "rationale": "Confirmed mutable default argument.",
                    "evidence": [
                        {
                            "file_path": "utils.py",
                            "line_range": "8",
                            "snippet_or_symbol": "load_records",
                        }
                    ],
                }
            ],
            "newly_discovered_findings": [],
        }
    )
    assert r2.critiques[0].stance == "AGREE"

    rev = RevisionOutput.model_validate(
        {
            "responses": [
                {
                    "from_agent": "Orion",
                    "finding_id": "ATLAS-01",
                    "resolution": "ACCEPTED",
                    "response": "Added line range clarification.",
                    "evidence": [
                        {
                            "file_path": "app.py",
                            "line_range": "12",
                            "snippet_or_symbol": "cursor.execute",
                        }
                    ],
                }
            ],
            "updated_findings": [],
            "ready_for_consensus": True,
            "unresolved_items": [],
        }
    )
    assert rev.ready_for_consensus is True


@pytest.mark.parametrize("codename", ["Atlas", "Nova", "Orion"])
def test_all_prompts_are_neutral_and_hide_real_model_names(codename: str) -> None:
    blobs = [
        build_round1_system_prompt(codename),
        build_round1_user_prompt("C:/repo/demo", "Review code", persona_codename=codename),
        build_round2_system_prompt(codename),
        build_round2_user_prompt("C:/repo/demo", "Review code", [{"codename": "Nova"}]),
        build_revision_system_prompt(codename),
        build_revision_user_prompt("C:/repo/demo", "Review code", [], []),
        build_report_synthesis_system_prompt(codename),
        build_report_synthesis_user_prompt("C:/repo/demo", "Review code", {"entries": []}),
        build_plan_round1_system_prompt(codename),
        build_plan_round1_user_prompt("C:/repo/demo", "Review code", {"agreed_findings": []}),
        build_plan_round2_system_prompt(codename),
        build_plan_round2_user_prompt("C:/repo/demo", "Review code", {}, []),
        build_plan_revision_system_prompt(codename),
        build_plan_revision_user_prompt("C:/repo/demo", "Review code", [], []),
        build_plan_synthesis_system_prompt(codename),
        build_plan_synthesis_user_prompt("C:/repo/demo", "Review code", {}, {}),
        build_disagreement_resolution_system_prompt(codename),
        build_disagreement_resolution_user_prompt("C:/repo/demo", "Review code", "analysis", []),
    ]
    combined = "\n".join(blobs).lower()
    assert codename in blobs[0]
    assert "no markdown" in combined
    assert ".md" in combined
    assert "fresh analysis" in combined
    for brand in FORBIDDEN_BRANDS:
        assert brand not in combined, f"Found forbidden brand/model token {brand!r} in prompts"

"""Neutral-alias prompt builders designed to prevent model/brand bias."""

from __future__ import annotations

import json
from typing import Any


LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "tr": "Turkish (Türkçe)",
    "fr": "French (Français)",
    "de": "German (Deutsch)",
    "sv": "Swedish (Svenska)",
    "ru": "Russian (Русский)",
    "zh": "Simplified Chinese (简体中文)",
    "hi": "Hindi (हिन्दी)",
}


def _common_rules(persona_codename: str, language: str = "tr") -> str:
    lang_code = (language or "tr").strip().lower()
    lang_name = LANGUAGE_NAMES.get(lang_code, "English")
    return (
        f"You are {persona_codename}, an independent senior software engineer on a "
        "collaborative technical review and planning team.\n"
        "Operating rules:\n"
        "1. STRICT READ-ONLY: Inspect files only using read-only file tools (e.g., read/glob/grep) "
        "or, if your environment provides only a read-only sandbox shell, strictly read-only inspection commands. "
        "Do NOT write, create, modify, edit, or delete any file in the repository, and do NOT run state-changing commands.\n"
        "1b. DIRECTORY BOUNDARY: Do NOT read, list, search, or inspect ANY file or folder outside the "
        "session's assigned repository path (and any explicitly approved extra directories listed in the prompt).\n"
        "2. FRESH CODE-ONLY (NO MARKDOWN): Do NOT read, open, search, or rely on any .md, .mdx, or .markdown files "
        "(including README, design docs, plans, TODOs, or agent instruction markdown files) or prior .planning/ notes. "
        "Perform a completely fresh analysis grounded exclusively in actual source code, tests, and runtime config files.\n"
        "3. OBJECTIVE & CONSTRUCTIVE: Address peers strictly by codename. Never belittle or dismiss "
        "another member; analyze every claim objectively using observable code evidence.\n"
        "4. EVIDENCE REQUIRED: Ground claims in concrete file_path, line_range, and snippet_or_symbol.\n"
        "5. OUTPUT FORMAT: Return ONLY a valid JSON object strictly conforming to the "
        "provided JSON Schema.\n"
        f"5b. OUTPUT LANGUAGE: Write ALL human-readable prose fields inside the JSON "
        f"(summary, title, description, root_cause, suggested_fix, impact, rationale, response, "
        f"open_questions, checklists, workflows, rules, skill_md_draft, etc.) strictly in {lang_name}. "
        "Keep JSON keys, enum values (AGREE, DISAGREE, ACCEPTED, REVISED, etc.), file paths, "
        "code identifiers, and neutral codenames unchanged."
    )


def _format_user_notes(user_notes: list[str] | None) -> str:
    if not user_notes:
        return ""
    lines = "\n".join(f"- {note}" for note in user_notes)
    return f"\n\nHuman reviewer steering notes (prioritize these):\n{lines}"


def _json_block(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


# --- Phase 1: Analysis ---


def build_round1_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the Round 1 blind-review system prompt using only the codename."""
    prefix = persona_codename.upper()
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. BLIND REVIEW: Conduct your own independent analysis based solely on the codebase.\n"
        "7. DEEP AUDIT COVERAGE: Systematically inspect for:\n"
        "   - real bugs, edge cases, race conditions, and incorrect behavior ('bug')\n"
        "   - security flaws and unsafe defaults ('security')\n"
        "   - leftover placeholders, mocks, dummies, stubs, hardcoded fake data, or silent swallowed errors in production code ('placeholder_mock')\n"
        "   - incomplete, partial, unwired, or incorrectly implemented features ('incomplete_impl')\n"
        "   - ambiguous contracts, unclear specs, and undocumented edge cases ('gray_area', also list decisions needed in open_questions)\n"
        "   - architecture/performance/maintainability gaps and concrete improvements ('architecture', 'performance', 'maintainability', 'missing_feature', 'improvement')\n"
        "8. ROOT CAUSE & FIX: For every finding, populate root_cause (why it happens, not just the symptom) and suggested_fix (concrete, verifiable change).\n"
        f"9. FINDING IDS: Number your findings sequentially with prefix '{prefix}-' "
        f"(e.g., {prefix}-01, {prefix}-02)."
    )


def build_round1_user_prompt(
    target_dir: str,
    task_description: str,
    persona_codename: str | None = None,
    prescan_summary: dict[str, Any] | None = None,
) -> str:
    """Build the Round 1 blind-review user prompt."""
    id_note = (
        f" Use finding IDs prefixed with '{persona_codename.upper()}-' (e.g., {persona_codename.upper()}-01)."
        if persona_codename
        else ""
    )
    prescan_section = (
        "\n\nUnverified read-only static pre-scan leads (verify each lead against actual code; "
        "dismiss false positives, confirm genuine issues with root_cause & suggested_fix, and look "
        "deeper beyond these markers):\n"
        f"{_json_block(prescan_summary)}"
        if prescan_summary and (prescan_summary.get("leads") or prescan_summary.get("total_files", 0) > 0)
        else ""
    )
    return (
        f"Repository path: {target_dir}\n"
        f"Review task: {task_description}"
        f"{prescan_section}\n\n"
        "Inspect the files in the repository path thoroughly (read-only) and return your "
        f"independent findings (with root_cause and suggested_fix), summary, and open questions as structured JSON.{id_note}"
    )


def build_round2_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the Round 2 cross-critique system prompt."""
    prefix = persona_codename.upper()
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. CROSS-REVIEW: Read each peer's Round 1 findings carefully. Verify claims against "
        "the actual code. Explicitly state what is accurate (AGREE), partially right "
        "(PARTIALLY_AGREE), incorrect (DISAGREE), or should be refined (SUGGEST_REVISION). "
        "Avoid rubber-stamping; cite concrete evidence for every stance.\n"
        f"7. NEW FINDINGS: If peer viewpoints revealed anything you missed, include it in "
        f"newly_discovered_findings with prefix '{prefix}-NEW-'."
    )


def build_round2_user_prompt(
    target_dir: str,
    task_description: str,
    peer_round1_entries: list[dict[str, Any]],
    user_notes: list[str] | None = None,
) -> str:
    """Build the Round 2 cross-critique user prompt (peer entries contain codenames only)."""
    return (
        f"Repository path: {target_dir}\n"
        f"Review task: {task_description}\n\n"
        "Peer Round 1 submissions from the shared Blackboard:\n"
        f"{_json_block(peer_round1_entries)}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Evaluate every peer finding objectively against the repository, citing exact "
        "target_agent (codename), target_finding_id, stance, rationale, and evidence."
    )


def build_revision_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the Round 3..N defense and revision system prompt."""
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. DEFENSE & REVISION: Read every critique directed at you. Accept valid points "
        "(ACCEPTED), revise your findings when partially right (REVISED), or defend your "
        "position with concrete code evidence (DEFENDED_WITH_EVIDENCE). Update your findings "
        "list accordingly.\n"
        "7. CONSENSUS FLAG: Set ready_for_consensus=true ONLY when all material disagreements "
        "are resolved; otherwise list remaining items in unresolved_items."
    )


def build_revision_user_prompt(
    target_dir: str,
    task_description: str,
    own_findings: list[dict[str, Any]],
    critiques_received: list[dict[str, Any]],
    user_notes: list[str] | None = None,
    round_number: int = 3,
    peer_latest_updates: list[dict[str, Any]] | None = None,
) -> str:
    """Build the Round 3..N defense/revision user prompt."""
    peer_section = (
        "\n\nLatest peer revisions, defenses, newly discovered items, and hybrid proposals (codenames only):\n"
        f"{_json_block(peer_latest_updates)}"
        if peer_latest_updates
        else ""
    )
    return (
        f"Repository path: {target_dir}\n"
        f"Review task: {task_description}\n"
        f"Discussion round: {round_number}\n\n"
        f"Your current findings:\n{_json_block(own_findings)}\n\n"
        f"Critiques and comments received from peers:\n{_json_block(critiques_received)}"
        f"{peer_section}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Respond to each peer critique constructively, produce your updated findings list, "
        "and indicate whether you are ready for consensus."
    )


def build_report_synthesis_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the Phase 1 consensus report synthesis system prompt."""
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. SYNTHESIS: Consolidate the team's agreed findings into a single neutral "
        "ConsensusReport with IDs like 'C-01', 'C-02'. Credit all contributing codenames "
        "accurately in agreed_by and contributing_agents. Preserve any genuine remaining "
        "disagreements in unresolved_disagreements rather than hiding them."
    )


def build_report_synthesis_user_prompt(
    target_dir: str,
    task_description: str,
    blackboard_summary: dict[str, Any],
    user_notes: list[str] | None = None,
    peer_revision_requests: list[dict[str, Any]] | None = None,
) -> str:
    """Build the Phase 1 consensus report synthesis user prompt."""
    revision_section = (
        "\n\nMANDATORY PEER REVISION REQUESTS from the previous synthesis draft "
        "(you MUST address every single request concretely in the updated report. "
        "EFFICIENCY RULE: Patch ONLY the specific requested revision items using existing Blackboard evidence; "
        "read ONLY the exact files/lines explicitly cited in these revision requests — do NOT re-scan the whole repository):\n"
        f"{_json_block(peer_revision_requests)}"
        if peer_revision_requests
        else ""
    )
    return (
        f"Repository path: {target_dir}\n"
        f"Review task: {task_description}\n\n"
        f"Full Blackboard history (codenames only):\n{_json_block(blackboard_summary)}"
        f"{_format_user_notes(user_notes)}"
        f"{revision_section}\n\n"
        "Produce the final ConsensusReport merging duplicate findings across members while "
        "retaining concrete evidence, root_cause, suggested_fix, source_finding_ids, agreed_by "
        "codenames, and open questions."
    )


# --- Phase 2: Solution & Implementation Plan ---


def build_plan_round1_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the Phase 2 blind planning Round 1 system prompt."""
    prefix = persona_codename.upper()
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. BLIND IMPLEMENTATION PLAN: Propose your own independent, actionable, step-by-step "
        "solution plan addressing the approved analysis report. Include exact target_files, "
        "dependencies, verification steps, and rollback notes.\n"
        f"7. STEP IDS: Prefix step IDs with '{prefix}-P' (e.g., {prefix}-P1, {prefix}-P2)."
    )


def build_plan_round1_user_prompt(
    target_dir: str,
    task_description: str,
    approved_report: dict[str, Any],
    user_notes: list[str] | None = None,
) -> str:
    """Build the Phase 2 blind planning Round 1 user prompt."""
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n\n"
        f"Approved Consensus Analysis Report:\n{_json_block(approved_report)}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Create an independent step-by-step implementation plan (read-only; do NOT modify files)."
    )


def build_plan_round2_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the Phase 2 cross-plan critique system prompt."""
    prefix = persona_codename.upper()
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. CROSS-PLAN REVIEW: Review each peer's proposed plan steps objectively. "
        "Identify sound steps (AGREE), gaps/risks (SUGGEST_REVISION or PARTIALLY_AGREE), "
        "or flawed approaches (DISAGREE). Propose missing_steps with prefix "
        f"'{prefix}-PNEW-' if critical steps were omitted."
    )


def build_plan_round2_user_prompt(
    target_dir: str,
    task_description: str,
    approved_report: dict[str, Any],
    peer_plan_entries: list[dict[str, Any]],
    user_notes: list[str] | None = None,
) -> str:
    """Build the Phase 2 cross-plan critique user prompt."""
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n\n"
        f"Approved Consensus Analysis Report:\n{_json_block(approved_report)}\n\n"
        f"Peer Plan Round 1 submissions:\n{_json_block(peer_plan_entries)}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Critique every peer plan step objectively, noting strengths, risks, ordering issues, "
        "and missing verification or rollback steps."
    )


def build_plan_revision_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the Phase 2 plan defense & revision system prompt."""
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. PLAN DEFENSE & REVISION: Evaluate critiques received on your plan steps. "
        "Accept sound improvements (ACCEPTED), refine steps (REVISED), or defend choices "
        "with evidence (DEFENDED_WITH_EVIDENCE). Return updated_steps and set "
        "ready_for_consensus=true only when all material plan disagreements are resolved."
    )


def build_plan_revision_user_prompt(
    target_dir: str,
    task_description: str,
    own_steps: list[dict[str, Any]],
    critiques_received: list[dict[str, Any]],
    user_notes: list[str] | None = None,
    round_number: int = 3,
    peer_latest_updates: list[dict[str, Any]] | None = None,
) -> str:
    """Build the Phase 2 plan defense & revision user prompt."""
    peer_section = (
        "\n\nLatest peer revisions, defenses, newly discovered items, and hybrid proposals (codenames only):\n"
        f"{_json_block(peer_latest_updates)}"
        if peer_latest_updates
        else ""
    )
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n"
        f"Planning discussion round: {round_number}\n\n"
        f"Your current plan steps:\n{_json_block(own_steps)}\n\n"
        f"Peer critiques received:\n{_json_block(critiques_received)}"
        f"{peer_section}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Respond to every critique, return your revised plan steps, and state readiness for consensus."
    )


def build_plan_synthesis_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the Phase 2 final implementation plan synthesis system prompt."""
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. PLAN SYNTHESIS: Merge the team's agreed plan into one authoritative "
        "FinalImplementationPlan with sequential step IDs ('S-01', 'S-02', ...), "
        "explicit target_files, dependencies, exact_changes, verification steps, rollback notes, "
        "overall verification_checklist, rollback_plan, and agreed_by codenames."
    )


def build_plan_synthesis_user_prompt(
    target_dir: str,
    task_description: str,
    approved_report: dict[str, Any],
    blackboard_summary: dict[str, Any],
    user_notes: list[str] | None = None,
    peer_revision_requests: list[dict[str, Any]] | None = None,
) -> str:
    """Build the Phase 2 final implementation plan synthesis user prompt."""
    revision_section = (
        "\n\nMANDATORY PEER REVISION REQUESTS from the previous plan draft "
        "(you MUST address every single request concretely in the updated plan. "
        "EFFICIENCY RULE: Patch ONLY the specific requested revision items using existing Blackboard evidence; "
        "read ONLY the exact files/lines explicitly cited in these revision requests — do NOT re-scan the whole repository):\n"
        f"{_json_block(peer_revision_requests)}"
        if peer_revision_requests
        else ""
    )
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n\n"
        f"Approved Consensus Analysis Report:\n{_json_block(approved_report)}\n\n"
        f"Planning Blackboard history (codenames only):\n{_json_block(blackboard_summary)}"
        f"{_format_user_notes(user_notes)}"
        f"{revision_section}\n\n"
        "Produce the final step-by-step FinalImplementationPlan agreed upon by the team."
    )


# --- Disagreement Resolution / Hybrid Alternatives ---


def build_disagreement_resolution_system_prompt(persona_codename: str, language: str = "tr") -> str:
    """Build the system prompt for resolving non-unanimous topics via hybrid alternatives."""
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. HYBRID ALTERNATIVE SYNTHESIS: For every unresolved or non-unanimous topic, "
        "objectively summarize the competing viewpoints and craft 2-3 concrete hybrid/combined "
        "alternatives that merge the strengths of each position. List explicit pros and cons, "
        "mark the single best option with recommended=true, and explain your rationale grounded "
        "in code evidence.\n"
        "7. CONSENSUS FLAG: Set ready_for_consensus=true when your recommended synthesis resolves "
        "all listed items; otherwise record genuine blockers in remaining_blockers."
    )


def build_disagreement_resolution_user_prompt(
    target_dir: str,
    task_description: str,
    phase: str,
    unresolved_topics: list[dict[str, Any]],
    user_notes: list[str] | None = None,
) -> str:
    """Build the user prompt for the hybrid-alternative disagreement resolution round."""
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n"
        f"Active phase: {phase}\n\n"
        f"Unresolved or non-unanimous items from the shared Blackboard:\n{_json_block(unresolved_topics)}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Re-examine the relevant source files (read-only, no markdown) and propose 2-3 hybrid "
        "alternatives combining the strongest parts of competing views for each item."
    )


# --- Mandatory Peer Sign-Off on Synthesized Report / Plan ---


def build_synthesis_signoff_system_prompt(persona_codename: str, kind: str, language: str = "tr") -> str:
    """Build the system prompt requiring explicit peer approval or revision requests."""
    if kind == "analysis_report":
        doc_label = "consolidated Consensus Analysis Report"
    elif kind == "implementation_plan":
        doc_label = "final Step-by-Step Implementation Plan"
    else:
        doc_label = "final Project Playbook (Tasks, Checklists, Tech List, Workflows, Rules & Skills)"
    return (
        f"{_common_rules(persona_codename, language)}\n"
        f"6. MANDATORY FINAL SIGN-OFF: Audit the drafted {doc_label} objectively against "
        "the actual source code, team discussion, and human notes.\n"
        "   - Set approved=true AND revision_requests=[] ONLY if every material finding/step/task/"
        "checklist/rule/skill, evidence reference, root cause, risk, and rollback detail is accurate, "
        "complete, and faithfully represents consensus.\n"
        "   - If ANY inaccuracy, omission, weak root cause, missing verification/rollback, or "
        "misrepresented team stance exists, set approved=false and provide concrete, actionable "
        "revision_requests referencing the exact IDs/files/lines.\n"
        "   - On follow-up sign-off attempts (attempt >= 2), focus STRICTLY on verifying whether "
        "previous revision requests and material factual errors were resolved. Do NOT introduce "
        "minor cosmetic or stylistic nitpicks."
    )


def build_synthesis_signoff_user_prompt(
    target_dir: str,
    task_description: str,
    kind: str,
    draft_payload: dict[str, Any],
    draft_markdown: str,
    user_notes: list[str] | None = None,
    attempt: int = 1,
) -> str:
    """Build the user prompt asking a peer to approve or request revisions on a draft."""
    if kind == "analysis_report":
        label = "ConsensusReport"
    elif kind == "implementation_plan":
        label = "FinalImplementationPlan"
    else:
        label = "FinalProjectPlaybook"
    focus_note = (
        "\nNOTE: This is a follow-up sign-off attempt. Verify ONLY whether the prior revision "
        "requests and any material factual errors are resolved; avoid minor stylistic nitpicks.\n"
        if attempt >= 2
        else ""
    )
    return (
        f"Repository path: {target_dir}\n"
        f"Task: {task_description}\n"
        f"Sign-off attempt: {attempt}\n"
        f"{focus_note}\n"
        f"Draft {label} (JSON):\n{_json_block(draft_payload)}\n\n"
        f"Draft Markdown preview:\n{draft_markdown}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Approve this draft ONLY if it is accurate and complete; otherwise set approved=false "
        "and list exact revision_requests."
    )


# --- Phase 3: Collaborative Project Playbook (Tasks, Checklists, Tech, Workflows, Rules, Skills) ---


def build_playbook_round1_system_prompt(persona_codename: str, language: str = "tr") -> str:
    prefix = persona_codename.upper()
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. BLIND PLAYBOOK DRAFT: Based on the codebase, approved analysis report, and approved "
        "implementation plan, independently propose a comprehensive, actionable Project Playbook "
        "containing: task_list, checklists (Pre-Dev, Implementation, QA, Release), tech_stack, "
        "project_workflows (project-specific step-by-step procedures), project_rules (mandatory "
        "guardrails & enforcement), and recommended_skills (project-specific agent skills with "
        "practical SKILL.md drafts).\n"
        f"7. ID PREFIXES: Tasks '{prefix}-T1', Workflows '{prefix}-W1', Rules '{prefix}-R1', "
        f"Skills '{prefix}-SK1'."
    )


def build_playbook_round1_user_prompt(
    target_dir: str,
    task_description: str,
    approved_report: dict[str, Any],
    approved_plan: dict[str, Any],
    user_notes: list[str] | None = None,
) -> str:
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n\n"
        f"Approved Consensus Analysis Report:\n{_json_block(approved_report)}\n\n"
        f"Approved Implementation Plan:\n{_json_block(approved_plan)}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Create an independent Project Playbook tailored strictly to this repository (read-only)."
    )


def build_playbook_round2_system_prompt(persona_codename: str, language: str = "tr") -> str:
    prefix = persona_codename.upper()
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. CROSS-PLAYBOOK REVIEW: Review every peer's proposed tasks, checklists, tech list, "
        "project workflows, rules, and recommended skills. Verify relevance to the real codebase. "
        "Use AGREE, PARTIALLY_AGREE, DISAGREE, or SUGGEST_REVISION citing target_agent and "
        "target_item_id.\n"
        f"7. MISSING ITEMS: Add missing_tasks ('{prefix}-TNEW-'), missing_rules "
        f"('{prefix}-RNEW-'), and missing_skills ('{prefix}-SKNEW-') where gaps exist."
    )


def build_playbook_round2_user_prompt(
    target_dir: str,
    task_description: str,
    approved_report: dict[str, Any],
    approved_plan: dict[str, Any],
    peer_playbook_entries: list[dict[str, Any]],
    user_notes: list[str] | None = None,
) -> str:
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n\n"
        f"Approved Consensus Analysis Report:\n{_json_block(approved_report)}\n\n"
        f"Approved Implementation Plan:\n{_json_block(approved_plan)}\n\n"
        f"Peer Playbook Round 1 submissions:\n{_json_block(peer_playbook_entries)}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Critique peer tasks, checklists, tech choices, workflows, rules, and skills objectively."
    )


def build_playbook_revision_system_prompt(persona_codename: str, language: str = "tr") -> str:
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. PLAYBOOK DEFENSE & REVISION: Respond to every critique received with ACCEPTED, "
        "REVISED, or DEFENDED_WITH_EVIDENCE. Produce updated_task_list, updated_checklists, "
        "updated_tech_stack, updated_workflows, updated_rules, and updated_skills.\n"
        "7. CONSENSUS FLAG: Set ready_for_consensus=true ONLY when all material disagreements "
        "on tasks, checklists, tech, workflows, rules, and skills are resolved."
    )


def build_playbook_revision_user_prompt(
    target_dir: str,
    task_description: str,
    own_playbook: dict[str, Any],
    critiques_received: list[dict[str, Any]],
    user_notes: list[str] | None = None,
    round_number: int = 3,
    peer_latest_updates: list[dict[str, Any]] | None = None,
) -> str:
    peer_section = (
        "\n\nLatest peer revisions, defenses, newly discovered items, and hybrid proposals (codenames only):\n"
        f"{_json_block(peer_latest_updates)}"
        if peer_latest_updates
        else ""
    )
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n"
        f"Playbook discussion round: {round_number}\n\n"
        f"Your current playbook draft:\n{_json_block(own_playbook)}\n\n"
        f"Peer critiques received:\n{_json_block(critiques_received)}"
        f"{peer_section}"
        f"{_format_user_notes(user_notes)}\n\n"
        "Respond to every critique, return your revised Playbook sections, and state readiness for consensus."
    )


def build_playbook_synthesis_system_prompt(persona_codename: str, language: str = "tr") -> str:
    return (
        f"{_common_rules(persona_codename, language)}\n"
        "6. PLAYBOOK SYNTHESIS: Merge the team's agreed outputs into one authoritative "
        "FinalProjectPlaybook with cohesive sequential IDs ('T-01', 'W-01', 'R-01', 'SK-01'), "
        "grouped checklists, concrete tech_stack rationale, enforced project_rules, practical "
        "project_workflows, ready-to-save SKILL.md drafts in recommended_skills, and agreed_by codenames."
    )


def build_playbook_synthesis_user_prompt(
    target_dir: str,
    task_description: str,
    approved_report: dict[str, Any],
    approved_plan: dict[str, Any],
    blackboard_summary: dict[str, Any],
    user_notes: list[str] | None = None,
    peer_revision_requests: list[dict[str, Any]] | None = None,
) -> str:
    revision_section = (
        "\n\nMANDATORY PEER REVISION REQUESTS from the previous playbook draft "
        "(you MUST address every single request concretely in the updated playbook. "
        "EFFICIENCY RULE: Patch ONLY the specific requested revision items using existing Blackboard evidence; "
        "read ONLY the exact files/lines explicitly cited in these revision requests — do NOT re-scan the whole repository):\n"
        f"{_json_block(peer_revision_requests)}"
        if peer_revision_requests
        else ""
    )
    return (
        f"Repository path: {target_dir}\n"
        f"Original task: {task_description}\n\n"
        f"Approved Consensus Analysis Report:\n{_json_block(approved_report)}\n\n"
        f"Approved Implementation Plan:\n{_json_block(approved_plan)}\n\n"
        f"Playbook Blackboard history (codenames only):\n{_json_block(blackboard_summary)}"
        f"{_format_user_notes(user_notes)}"
        f"{revision_section}\n\n"
        "Produce the final FinalProjectPlaybook agreed upon by the entire team."
    )

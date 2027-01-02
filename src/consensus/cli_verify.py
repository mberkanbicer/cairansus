"""CLI verification harness for auth checks and live Round 1 blind reviews."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from consensus.config import DEFAULT_TEAM, AgentPersona
from consensus.prompts import build_round1_system_prompt, build_round1_user_prompt
from consensus.providers import RunRequest, RunResult, get_provider
from consensus.schemas import Round1Output

DEFAULT_TASK = (
    "Perform a focused code review of this small Python project. "
    "Identify concrete bugs, security vulnerabilities, resource leaks, and edge cases."
)


def _select_team(providers_arg: str) -> list[AgentPersona]:
    requested: list[str] = [p.strip().lower() for p in providers_arg.split(",") if p.strip()]
    by_provider = {persona.provider: persona for persona in DEFAULT_TEAM}
    team: list[AgentPersona] = []
    for name in requested:
        if name not in by_provider:
            raise SystemExit(
                f"Unknown provider {name!r}. Valid choices: {', '.join(by_provider.keys())}"
            )
        team.append(by_provider[name])
    return team


async def _check_all_auth(team: list[AgentPersona]) -> int:
    statuses = await asyncio.gather(
        *(get_provider(p.provider).check_auth() for p in team)
    )
    print("\n=== Auth Status ===")
    print(f"{'Codename':<10} {'Provider':<10} {'Auth':<8} {'Binary':<52} Detail")
    print("-" * 110)
    all_ok = True
    for persona, status in zip(team, statuses):
        flag = "OK" if status.authenticated else "NO"
        if not status.authenticated:
            all_ok = False
        detail_one_line = " ".join(status.detail.split())[:80]
        binary = status.binary_path or "<not found>"
        print(f"{persona.codename:<10} {status.provider:<10} {flag:<8} {binary:<52} {detail_one_line}")
    return 0 if all_ok else 1


async def _run_round1(
    team: list[AgentPersona],
    target_dir: Path,
    task: str,
    timeout_seconds: int,
    idle_timeout_seconds: int = 600,
    language: str = "en",
    show_raw_on_error: bool = True,
) -> int:
    resolved_target = target_dir.resolve()
    if not resolved_target.is_dir():
        raise SystemExit(f"Target directory does not exist: {resolved_target}")

    print(f"\n=== Blind Round 1 ({resolved_target}) ===")
    coros = []
    for persona in team:
        provider = get_provider(persona.provider)
        request = RunRequest(
            persona=persona,
            target_dir=resolved_target,
            system_prompt=build_round1_system_prompt(persona.codename, language),
            user_prompt=build_round1_user_prompt(
                str(resolved_target),
                task,
                persona_codename=persona.codename,
            ),
            output_schema=Round1Output,
            timeout_seconds=timeout_seconds,
            idle_timeout_seconds=idle_timeout_seconds,
        )
        coros.append(provider.run(request))

    results: list[RunResult] = await asyncio.gather(*coros)
    all_ok = True
    for res in results:
        status = "PASS" if res.success else "FAIL"
        if not res.success:
            all_ok = False
        print(f"\n[{status}] {res.codename} (provider={res.provider}, {res.duration_seconds:.1f}s)")
        if res.success and res.parsed_output is not None:
            output = Round1Output.model_validate(res.parsed_output)
            print(f"  Summary: {output.summary[:200]}")
            print(f"  Findings ({len(output.findings)}):")
            for finding in output.findings:
                print(f"    - {finding.id} [{finding.severity}/{finding.category}] {finding.title}")
            if output.open_questions:
                print(f"  Open questions: {len(output.open_questions)}")
        else:
            print(f"  Error: {res.error}")
            if show_raw_on_error:
                if res.raw_stdout:
                    print(f"  Raw stdout (first 600 chars): {res.raw_stdout[:600]!r}")
                if res.raw_stderr:
                    print(f"  Raw stderr (first 600 chars): {res.raw_stderr[:600]!r}")
    return 0 if all_ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Cairensus CLI providers.")
    parser.add_argument(
        "--auth-only",
        action="store_true",
        help="Only check binary discovery and authentication status.",
    )
    parser.add_argument(
        "--target",
        type=Path,
        default=Path("tests/fixtures/sample_repo"),
        help="Target directory for Round 1 review.",
    )
    parser.add_argument(
        "--providers",
        type=str,
        default="claude,codex,agy",
        help="Comma-separated providers to test (claude,codex,agy).",
    )
    parser.add_argument(
        "--task",
        type=str,
        default=DEFAULT_TASK,
        help="Review task prompt for Round 1.",
    )
    parser.add_argument(
        "--lang",
        type=str,
        default="en",
        help="Prompt output language code (en, tr, fr, de, sv, ru, zh, hi).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=1800,
        help="Per-provider hard ceiling timeout in seconds.",
    )
    parser.add_argument(
        "--idle-timeout",
        type=int,
        default=600,
        help="Per-provider idle output timeout in seconds.",
    )
    args = parser.parse_args(argv)
    team = _select_team(args.providers)

    auth_rc = asyncio.run(_check_all_auth(team))
    if args.auth_only:
        return auth_rc

    if auth_rc != 0:
        print("\nNote: one or more providers reported unauthenticated; still attempting only if ready.")
        return auth_rc

    return asyncio.run(
        _run_round1(
            team,
            args.target,
            args.task,
            args.timeout,
            idle_timeout_seconds=args.idle_timeout,
            language=args.lang,
        )
    )


if __name__ == "__main__":
    sys.exit(main())

"""Provider registry for CLI and API-key adapters."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from consensus.config import ProviderKind
from consensus.providers.agy import AgyCliProvider
from consensus.providers.api_provider import ApiModelProvider
from consensus.providers.base import AuthStatus, ModelProvider, RunRequest, RunResult
from consensus.providers.claude import ClaudeCliProvider
from consensus.providers.codex import CodexCliProvider
from consensus.providers.custom_cli import CustomCliProvider

SecretResolver = Callable[[str], Awaitable[str | None]]


def get_provider(
    kind: ProviderKind,
    secret_resolver: SecretResolver | None = None,
) -> ModelProvider:
    if kind == "claude":
        return ClaudeCliProvider()
    if kind == "codex":
        return CodexCliProvider()
    if kind == "agy":
        return AgyCliProvider()
    if kind == "custom_cli":
        return CustomCliProvider()
    if kind in ("openai_api", "anthropic_api", "gemini_api"):
        return ApiModelProvider(kind, secret_resolver=secret_resolver)
    raise ValueError(f"Unsupported provider: {kind!r}")


__all__ = [
    "AgyCliProvider",
    "ApiModelProvider",
    "AuthStatus",
    "ClaudeCliProvider",
    "CodexCliProvider",
    "CustomCliProvider",
    "ModelProvider",
    "RunRequest",
    "RunResult",
    "get_provider",
]

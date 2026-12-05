"""Provider-independent AI service interface and concrete adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from app.core.config import Settings
from app.services.local_grounded_ai import LocalGroundedAIProviderMixin


@dataclass(frozen=True)
class AIRequest:
    """Normalized request payload sent to any AI provider."""

    prompt: str
    system_prompt: str = ""
    temperature: float = 0.2
    max_tokens: int = 2048
    response_format: Literal["text", "json"] = "text"
    seed: int | None = None
    model: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AIResponse:
    """Normalized response returned by an AI provider."""

    content: str
    provider: str
    model: str
    usage: dict[str, int] = field(default_factory=dict)


class AIProvider(ABC):
    """Abstract base class for provider-independent AI integrations."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier of the AI provider."""

    @property
    def model_name(self) -> str:
        """Default model identifier used by this provider."""
        return ""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when required credentials and model settings are present."""

    @abstractmethod
    async def generate(self, request: AIRequest) -> AIResponse:
        """Generate a completion from the normalized AIRequest."""


class UnconfiguredAIProvider(AIProvider):
    """Fallback provider used before an AI backend is configured."""

    def __init__(self, provider: str = "unconfigured") -> None:
        self._provider = provider

    @property
    def provider_name(self) -> str:
        return self._provider

    def is_configured(self) -> bool:
        return False

    async def generate(self, request: AIRequest) -> AIResponse:
        raise NotImplementedError(
            "AI generation pipeline is not enabled when provider is unconfigured. "
            "Configure AI_PROVIDER='openai' or 'local'."
        )


class LocalGroundedAIProvider(AIProvider, LocalGroundedAIProviderMixin):
    """Deterministic local synthesizer grounded in repository AST/codebase context."""

    @property
    def provider_name(self) -> str:
        return "local-grounded"

    @property
    def model_name(self) -> str:
        return "codebase-context-v1"

    def is_configured(self) -> bool:
        return True

    async def generate(self, request: AIRequest) -> AIResponse:
        if request.metadata.get("task") == "reference_solution":
            content = self.build_reference_implementation(request.metadata)
        else:
            content = self.build_grounded_challenge(request.metadata, seed=request.seed)
        return AIResponse(
            content=content,
            provider=self.provider_name,
            model=request.model or self.model_name,
            usage={"prompt_tokens": len(request.prompt) // 4, "completion_tokens": len(content) // 4},
        )


class OpenAICompatibleAIProvider(AIProvider):
    """Provider adapter for OpenAI and OpenAI-compatible Chat Completions APIs."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: int = 60,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model or "gpt-4o-mini"
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_name(self) -> str:
        return self._model

    def is_configured(self) -> bool:
        return bool(self._api_key and self._model)

    async def generate(self, request: AIRequest) -> AIResponse:
        if not self._api_key:
            raise ValueError("AI_API_KEY must be set to call the OpenAI-compatible provider.")

        model = request.model or self._model
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})

        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.seed is not None:
            body["seed"] = request.seed
        if request.response_format == "json":
            body["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            resp = await client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()

        choices = data.get("choices", [])
        if not choices:
            raise ValueError("AI provider returned no completion choices.")
        content = choices[0].get("message", {}).get("content", "")
        usage = data.get("usage", {})
        return AIResponse(
            content=content,
            provider=self.provider_name,
            model=data.get("model", model),
            usage={
                "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                "completion_tokens": int(usage.get("completion_tokens", 0)),
                "total_tokens": int(usage.get("total_tokens", 0)),
            },
        )


def get_ai_provider(
    settings: Settings,
    *,
    provider_override: str | None = None,
    allow_local_fallback: bool = False,
) -> AIProvider:
    """Resolve the active AI provider interface from settings or explicit override."""
    selected = (provider_override or settings.ai_provider or "unconfigured").strip().lower()

    if selected in {"openai", "openai_compatible"}:
        return OpenAICompatibleAIProvider(
            api_key=settings.ai_api_key,
            model=settings.ai_model or "gpt-4o-mini",
            base_url=settings.ai_base_url,
            timeout_seconds=settings.ai_timeout_seconds,
        )

    if selected in {"local", "local-grounded", "deterministic"}:
        return LocalGroundedAIProvider()

    if selected == "unconfigured" and allow_local_fallback:
        return LocalGroundedAIProvider()

    return UnconfiguredAIProvider(provider=settings.ai_provider or "unconfigured")

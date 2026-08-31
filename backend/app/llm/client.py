"""LLM client abstraction. AnthropicLLMClient is what the app uses at runtime
(design doc section 10: "LLM: Claude API"). FakeLLMClient lets tools/skills/
the orchestrator be exercised in tests without network access or an API key.
"""

from __future__ import annotations

from typing import Protocol

from backend.app.core.config import get_settings


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class AnthropicLLMClient:
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.anthropic_api_key
        self._model = model or settings.anthropic_model
        if not self._api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Set it in .env or the environment, "
                "or use FakeLLMClient for offline/testing use."
            )
        import anthropic  # imported lazily so the package is only required when actually used

        self._client = anthropic.Anthropic(api_key=self._api_key)
        self.last_tokens_used = 0

    def complete(self, system: str, user: str) -> str:
        response = self._client.messages.create(
            model=self._model,
            max_tokens=4000,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        self._record_usage(response)
        return "".join(block.text for block in response.content if getattr(block, "type", "") == "text")

    def create_message(self, *, system: str, messages: list, tools: list | None = None, max_tokens: int = 4096):
        """One raw Messages API call with tools — the agentic analysis loop
        needs the tool_use blocks and the full content list (to echo thinking
        blocks back), so this returns the SDK Message rather than text."""
        kwargs: dict = dict(model=self._model, max_tokens=max_tokens, system=system, messages=messages)
        if tools:
            kwargs["tools"] = tools
            # system + tool definitions are a stable prefix across every step of
            # the loop (and across turns) — let the API cache them.
            kwargs["cache_control"] = {"type": "ephemeral"}
        response = self._client.messages.create(**kwargs)
        self._record_usage(response)
        return response

    def parse(self, *, system: str, user: str, output_format, max_tokens: int = 2000):
        """Structured output: returns an instance of the pydantic `output_format`."""
        response = self._client.messages.parse(
            model=self._model, max_tokens=max_tokens, system=system,
            messages=[{"role": "user", "content": user}], output_format=output_format,
        )
        self._record_usage(response)
        return response.parsed_output

    def _record_usage(self, response) -> None:
        usage = getattr(response, "usage", None)
        if usage is not None:
            self.last_input_tokens = usage.input_tokens or 0
            self.last_output_tokens = usage.output_tokens or 0
            self.last_cache_read_tokens = getattr(usage, "cache_read_input_tokens", 0) or 0
            self.last_tokens_used = self.last_input_tokens + self.last_output_tokens


class FakeLLMClient:
    """Deterministic stand-in for tests / offline demo. Optionally takes a
    dict of {substring_in_prompt: canned_response} to customize; otherwise
    echoes a templated response that still exercises the calling code."""

    def __init__(self, canned: dict[str, str] | None = None) -> None:
        self.canned = canned or {}
        self.calls: list[tuple[str, str]] = []
        self.last_tokens_used = 0

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        response = f"[FakeLLM response for prompt starting with: {user[:80]!r}]"
        for key, canned_response in self.canned.items():
            if key in user or key in system:
                response = canned_response
                break
        self.last_tokens_used = len((system + user + response).split())
        return response


def get_llm_client() -> LLMClient:
    settings = get_settings()
    if not settings.anthropic_api_key:
        return FakeLLMClient()
    return AnthropicLLMClient()

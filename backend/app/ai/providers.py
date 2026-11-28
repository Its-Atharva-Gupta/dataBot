"""AI clients behind one small interface: send a system prompt and a user message, get a JSON object
back. DeepSeek (and any OpenAI-compatible API) uses the openai SDK, Groq its own SDK, Claude the
anthropic SDK. Every failure becomes AIError, so callers fall back without caring which one broke."""

from __future__ import annotations

import json
from typing import Protocol

from app.config import Settings


class AIError(RuntimeError):
    pass


class JsonModel(Protocol):
    label: str

    def complete_json(self, system: str, user: str, *, timeout: float, schema: dict | None = None,
                      max_tokens: int = 2000) -> dict: ...


def _parse(text: str | None) -> dict:
    if not text:
        raise AIError("empty reply")
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AIError(f"reply was not JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise AIError("reply was not a JSON object")
    return data


class OpenAICompatible:
    """DeepSeek and other OpenAI-compatible APIs, in JSON mode."""

    def __init__(self, api_key: str, base_url: str, model: str, label: str, thinking: str | None = None):
        from openai import OpenAI

        # No SDK retries: after a timeout the SDK would try again and double the wait. The caller
        # already has a fallback, so one bounded attempt is the right shape.
        self._client = OpenAI(api_key=api_key, base_url=base_url, max_retries=0)
        self.model = model
        self.label = label
        # None sends nothing (other OpenAI-compatible APIs may reject unknown parameters).
        self._thinking: dict = {}
        if thinking == "off":
            self._thinking = {"extra_body": {"thinking": {"type": "disabled"}}}
        elif thinking:
            self._thinking = {"reasoning_effort": thinking}

    def complete_json(self, system, user, *, timeout, schema=None, max_tokens=2000):
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_object"},
                temperature=0.2,
                max_tokens=max_tokens,  # thinking tokens count against this too
                timeout=timeout,
                **self._thinking,
            )
        except Exception as exc:  # network, auth, rate limit, timeout: all mean "use the fallback"
            raise AIError(f"{type(exc).__name__}: {exc}") from exc
        choice = resp.choices[0] if resp.choices else None
        if choice is None or choice.finish_reason == "length":
            raise AIError("reply was cut off")
        return _parse(choice.message.content)


class Groq:
    def __init__(self, api_key: str, model: str):
        from groq import Groq as GroqClient

        self._client = GroqClient(api_key=api_key, max_retries=0)
        self.model = model
        self.label = f"Groq {model}"

    def complete_json(self, system, user, *, timeout, schema=None, max_tokens=2000):
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_object"},
                temperature=0.2,
                max_tokens=max_tokens,
                timeout=timeout,
            )
        except Exception as exc:
            raise AIError(f"{type(exc).__name__}: {exc}") from exc
        return _parse(resp.choices[0].message.content if resp.choices else None)


class Anthropic:
    """Claude, with the reply shape enforced by structured outputs."""

    def __init__(self, api_key: str, model: str):
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key, max_retries=0)
        self.model = model
        self.label = "Claude Haiku 5.5" if model == "claude-haiku-5-5" else model

    def complete_json(self, system, user, *, timeout, schema=None, max_tokens=2000):
        output_config: dict = {"effort": "low"}
        if schema:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        try:
            resp = self._client.with_options(timeout=timeout).messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config=output_config,
            )
        except Exception as exc:
            raise AIError(f"{type(exc).__name__}: {exc}") from exc
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise AIError(f"stopped: {resp.stop_reason}")
        return _parse(next((b.text for b in resp.content if b.type == "text"), None))


def planner_model(s: Settings) -> JsonModel | None:
    """None means: use the rules planner."""
    if s.planner_provider == "deepseek" and s.deepseek_api_key:
        return OpenAICompatible(s.deepseek_api_key, s.deepseek_base_url, s.planner_model, _deepseek_label(s.planner_model),
                                thinking=s.planner_thinking)
    if s.planner_provider == "openai_compatible" and s.openai_compatible_api_key and s.openai_compatible_base_url:
        return OpenAICompatible(s.openai_compatible_api_key, s.openai_compatible_base_url, s.planner_model, s.planner_model)
    return None


def summary_model(s: Settings) -> JsonModel | None:
    """None means: use the template writer."""
    if s.summary_provider == "deepseek" and s.deepseek_api_key:
        return OpenAICompatible(s.deepseek_api_key, s.deepseek_base_url, s.summary_model, _deepseek_label(s.summary_model),
                                thinking=s.summary_thinking)
    if s.summary_provider == "groq" and s.groq_api_key:
        return Groq(s.groq_api_key, s.summary_model)
    if s.summary_provider == "anthropic" and s.anthropic_api_key:
        return Anthropic(s.anthropic_api_key, s.summary_model)
    return None


def _deepseek_label(model: str) -> str:
    return "DeepSeek Flash" if model in ("deepseek-flash", "deepseek-v4-flash") else model

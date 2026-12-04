# Copyright 2026 NetApp Instaclustr contributors. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Text inference over native Anthropic Messages or OpenAI Chat Completions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ProviderSettings(Protocol):
    use_openai: bool
    use_anthropic: bool


@dataclass(frozen=True)
class Completion:
    text: str
    prompt_tokens: int
    completion_tokens: int


def anthropic_base_url(url: str) -> str:
    """The Anthropic SDK adds /v1/messages to its base URL."""
    return url.rstrip("/").removesuffix("/v1")


class InferenceClient:
    """One role-specific endpoint. The agent owns its client lifecycle."""

    def __init__(
        self,
        settings: ProviderSettings,
        *,
        base_url: str,
        api_key: str,
        timeout: float,
    ) -> None:
        self._use_anthropic = settings.use_anthropic
        self._client = None
        if (self._use_anthropic or settings.use_openai) and not api_key:
            # Configuration and services can load before credentials are supplied.
            # Report the missing credential when an inference request needs it.
            return
        if self._use_anthropic:
            from anthropic import AsyncAnthropic

            self._client = AsyncAnthropic(
                base_url=anthropic_base_url(base_url),
                api_key=api_key,
                timeout=timeout,
                max_retries=0,
            )
        else:
            from openai import AsyncOpenAI

            self._client = AsyncOpenAI(
                base_url=base_url,
                api_key=api_key or "not-needed",
                timeout=timeout,
                max_retries=0,
            )

    async def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
    ) -> Completion:
        if self._client is None:
            key = "ANTHROPIC_API_KEY" if self._use_anthropic else "OPENAI_API_KEY"
            raise RuntimeError(f"Set {key} for the selected inference provider.")

        if self._use_anthropic:
            # The lab's system instructions precede the user/assistant turns.
            start = 0
            while start < len(messages) and messages[start]["role"] == "system":
                start += 1
            system = "\n\n".join(message["content"] for message in messages[:start])
            response = await self._client.messages.create(
                model=model,
                messages=messages[start:],
                max_tokens=max_tokens,
                **({"system": system} if system else {}),
            )
            text = "".join(block.text for block in response.content if block.type == "text")
            usage = response.usage
            prompt_tokens = usage.input_tokens
            completion_tokens = usage.output_tokens
        else:
            response = await self._client.chat.completions.create(
                model=model,
                messages=messages,
                max_completion_tokens=max_tokens,
            )
            if not response.choices:
                raise RuntimeError("LLM service returned no choices")
            text = response.choices[0].message.content
            usage = response.usage
            prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
            completion_tokens = getattr(usage, "completion_tokens", 0) or 0
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("LLM service returned no text content")
        return Completion(text.strip(), prompt_tokens, completion_tokens)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()

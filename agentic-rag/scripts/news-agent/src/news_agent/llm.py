# Copyright 2026 NetApp Instaclustr contributors. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Role-specific model clients for News planning, review, and synthesis."""
from __future__ import annotations

from typing import Protocol

from ..common.config import Settings
from ..common.inference_client import InferenceClient
from ..common.logging import get_logger

LOGGER = get_logger(__name__)


class ModelGateway(Protocol):
    async def orchestrator_completion(self, messages: list[dict[str, str]]) -> str: ...
    async def generator_completion(self, messages: list[dict[str, str]]) -> str: ...


class LocalModelGateway:
    """Call the configured orchestration and synthesis endpoints."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._orchestrator = InferenceClient(
            settings,
            base_url=settings.orch_url,
            api_key=settings.orch_api_key,
            timeout=settings.orch_request_timeout,
        )
        self._generator = InferenceClient(
            settings,
            base_url=settings.llm_url,
            api_key=settings.llm_api_key,
            timeout=settings.llm_request_timeout,
        )

    async def orchestrator_completion(self, messages: list[dict[str, str]]) -> str:
        LOGGER.debug("Calling orchestration model %s at %s", self.settings.orch_model, self.settings.orch_url)
        completion = await self._orchestrator.complete(
            model=self.settings.orch_model,
            messages=messages,
            max_tokens=self.settings.orch_max_tokens,
        )
        return completion.text

    async def generator_completion(self, messages: list[dict[str, str]]) -> str:
        LOGGER.debug("Calling synthesis model %s at %s", self.settings.llm_model, self.settings.llm_url)
        completion = await self._generator.complete(
            model=self.settings.llm_model,
            messages=messages,
            max_tokens=self.settings.llm_max_tokens,
        )
        return completion.text


__all__ = ["LocalModelGateway", "ModelGateway"]

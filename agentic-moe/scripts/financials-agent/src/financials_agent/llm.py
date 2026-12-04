# Copyright 2026 NetApp Instaclustr contributors. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Model calls and audit traces for Financial planning, review, and synthesis."""
from __future__ import annotations

import time

from ..common.config import Settings
from ..common.inference_client import InferenceClient
from ..common.logging import get_logger, log_payload

from .models import Evidence, FinancialPlan, ModelCallTrace
from .prompts import (
    PLANNER_SYSTEM_PROMPT,
    planner_user_prompt,
    release_verifier_messages,
    synthesis_messages,
)

LOGGER = get_logger(__name__)


class ModelGatewayError(RuntimeError):
    """Model endpoint failure paired with a data-minimized trace record."""

    def __init__(self, message: str, trace: ModelCallTrace):
        super().__init__(message)
        self.trace = trace


class OpenAIModelGateway:
    """Call the configured orchestration and synthesis endpoints."""

    def __init__(self, settings: Settings):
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

    async def _complete(
        self,
        *,
        role: str,
        client: InferenceClient,
        endpoint: str,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
    ) -> tuple[str, ModelCallTrace]:
        started = time.perf_counter()
        LOGGER.debug(
            "Model request started role=%s model=%s endpoint=%s",
            role,
            model,
            endpoint,
        )
        log_payload(
            LOGGER,
            f"Model request payload role={role}",
            {
                "role": role,
                "endpoint": endpoint,
                "model": model,
                "messages": messages,
                "max_completion_tokens": max_tokens,
            },
        )
        try:
            completion = await client.complete(
                model=model,
                messages=messages,
                max_tokens=max_tokens,
            )
            trace = ModelCallTrace(
                role=role,
                model=model,
                endpoint=endpoint,
                latency_ms=(time.perf_counter() - started) * 1000,
                ok=True,
                prompt_tokens=completion.prompt_tokens,
                completion_tokens=completion.completion_tokens,
            )
            LOGGER.info(
                "Model request completed role=%s ok=true latency_ms=%.2f prompt_tokens=%d completion_tokens=%d",
                role,
                trace.latency_ms,
                trace.prompt_tokens,
                trace.completion_tokens,
            )
            log_payload(
                LOGGER,
                f"Model response payload role={role}",
                {
                    "content": completion.text,
                    "trace": trace.to_dict(),
                },
            )
            return completion.text, trace
        except Exception as exc:
            trace = ModelCallTrace(
                role=role,
                model=model,
                endpoint=endpoint,
                latency_ms=(time.perf_counter() - started) * 1000,
                ok=False,
                error=str(exc),
            )
            LOGGER.exception(
                "Model request failed role=%s model=%s endpoint=%s latency_ms=%.2f",
                role,
                model,
                endpoint,
                trace.latency_ms,
            )
            log_payload(
                LOGGER,
                f"Model error payload role={role}",
                trace.to_dict(),
            )
            raise ModelGatewayError(str(exc), trace) from exc

    async def plan(
        self,
        question: str,
        baseline: FinancialPlan,
    ) -> tuple[str, ModelCallTrace]:
        messages = [
            {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
            {"role": "user", "content": planner_user_prompt(question, baseline)},
        ]
        return await self._complete(
            role="planner",
            client=self._orchestrator,
            endpoint=self.settings.orch_url,
            model=self.settings.orch_model,
            messages=messages,
            max_tokens=min(self.settings.orch_max_tokens, 2048),
        )

    async def synthesize(
        self,
        question: str,
        plan: FinancialPlan,
        evidence: list[Evidence],
        audit_id: str,
        retry_reasons: list[str] | None = None,
        previous_answer: str | None = None,
    ) -> tuple[str, ModelCallTrace]:
        return await self._complete(
            role="answer_retry" if retry_reasons else "answer",
            client=self._generator,
            endpoint=self.settings.llm_url,
            model=self.settings.llm_model,
            messages=synthesis_messages(
                question,
                plan,
                evidence,
                audit_id,
                retry_reasons=retry_reasons,
                previous_answer=previous_answer,
            ),
            max_tokens=self.settings.llm_max_tokens,
        )

    async def verify(
        self,
        question: str,
        answer: str,
        evidence: list[Evidence],
    ) -> tuple[str, ModelCallTrace]:
        return await self._complete(
            role="release_verifier",
            client=self._orchestrator,
            endpoint=self.settings.orch_url,
            model=self.settings.orch_model,
            messages=release_verifier_messages(question, answer, evidence),
            max_tokens=self.settings.orch_max_tokens,
        )


__all__ = ["ModelGatewayError", "OpenAIModelGateway"]

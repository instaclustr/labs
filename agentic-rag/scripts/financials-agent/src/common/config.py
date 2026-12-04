# Copyright 2026 NetApp Instaclustr contributors. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Configuration loading for the Financials Agent and local model servers."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .logging import refresh_log_levels


@dataclass
class Settings:
    """Runtime configuration for A2A, MCP, RAG, and local model endpoints."""

    # OpenSearch and embeddings
    opensearch_host: str = "127.0.0.1"
    opensearch_port: int = 9200
    opensearch_user: str = ""
    opensearch_password: str = ""
    opensearch_disable_ssl_certs: bool = False
    opensearch_index: str = "agenticrag-finfile-vector-chunks"

    # Embeddings and retrieval
    # use sentence-transformers/all-MiniLM-L6-v2 for systems without GPU acceleration
    # use Qwen/Qwen3-Embedding-0.6B for more production-like results
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    rag_top_k: int = 3
    rag_num_candidates: int = 3

    # which setting
    use_external_ai: bool = False
    use_openai: bool = False
    use_anthropic: bool = False

    # OpenAI-compatible Nemotron routing/verifier service
    orch_url: str = "http://127.0.0.1:8002/v1"
    orch_api_key: str = "not-needed"
    orch_model: str = "nvidia/Nemotron-Orchestrator-8B"
    orch_max_tokens: int = 127000
    orch_request_timeout: float = 600.0

    # OpenAI-compatible Qwen synthesis service
    llm_url: str = "http://127.0.0.1:8001/v1"
    llm_api_key: str = "not-needed"
    llm_model: str = "Qwen/Qwen2.5-7B-Instruct-1M"
    llm_max_tokens: int = 127000
    llm_request_timeout: float = 600.0

    # Official MCP server/client
    financials_mcp_host: str = "0.0.0.0"
    financials_mcp_port: int = 8766
    financials_mcp_url: str = "http://127.0.0.1:8766/mcp"
    finnhub_api_key: str = ""
    finnhub_api_base: str = "https://finnhub.io/api/v1"
    mcp_call_timeout: float = 30.0

    # A2A service
    financials_agent_host: str = "0.0.0.0"
    financials_agent_port: int = 9002
    financials_agent_url: str = "http://127.0.0.1:9002"

    # Governance
    audit_log_path: str = "./logs/financials-audit.jsonl"
    release_checks_enabled: bool = True
    policy_checks_enabled: bool = True
    evidence_checks_enabled: bool = True


def _get_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None or value.strip() == "" else value.strip()


def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _get_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _get_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default


def _load_dotenv(env_file: str | None) -> None:
    if env_file:
        load_dotenv(env_file, override=False)
        return

    project_root = Path(__file__).resolve().parents[2]
    for candidate in (Path.cwd() / ".env", project_root / ".env", project_root.parents[1] / ".env"):
        if candidate.exists():
            load_dotenv(candidate, override=False)
            return


def load_settings(env_file: str | None = None) -> Settings:
    """Load environment-backed settings while retaining safe local defaults."""
    _load_dotenv(env_file)
    refresh_log_levels()

    host = _get_str("FINANCIALS_AGENT_HOST", Settings.financials_agent_host)
    port = _get_int("FINANCIALS_AGENT_PORT", Settings.financials_agent_port)
    agent_url = _get_str(
        "FINANCIALS_AGENT_URL",
        _get_str("APP_URL", f"http://127.0.0.1:{port}"),
    ).rstrip("/")

    _use_external_ai = _get_bool("USE_EXTERNAL_AI", False)
    _use_openai = _get_bool("USE_EXTERNAL_OPENAI", False)
    _use_anthropic = _get_bool("USE_EXTERNAL_ANTHROPIC", False)
    if _use_openai:
        _use_anthropic = _use_external_ai = False
    elif _use_anthropic:
        _use_external_ai = False
    elif not _use_external_ai:
        _use_anthropic = bool(_get_str("ANTHROPIC_API_KEY", "")) and not _get_str("OPENAI_API_KEY", "")
        _use_openai = not _use_anthropic

    # ORCH
    _orch_url = _get_str("ORCH_URL", "https://api.openai.com/v1")
    _orch_api_key = _get_str("OPENAI_API_KEY", "")
    _orch_model = _get_str("ORCH_MODEL", _get_str("OPENAI_MODEL", "gpt-6-luna"))
    _orch_max_tokens = _get_int("ORCH_MAX_TOKENS", Settings.orch_max_tokens)
    if _use_anthropic:
        _orch_url = _get_str("ORCH_URL", "https://api.anthropic.com/v1")
        _orch_api_key = _get_str("ANTHROPIC_API_KEY", "")
        _orch_model = _get_str("ORCH_MODEL", _get_str("ANTHROPIC_MODEL", "claude-haiku-5-5"))
    elif _use_external_ai:
        _orch_url = _get_str("ORCH_URL", "http://127.0.0.1:8002/v1")
        _orch_api_key = _get_str("EXTERNAL_ORCH_API_KEY", "not-needed")
        _orch_model = _get_str("EXTERNAL_ORCH_MODEL", _get_str("ORCH_MODEL", ""))

    # LLM
    _llm_url = _get_str("LLM_URL", "https://api.openai.com/v1")
    _llm_api_key = _get_str("OPENAI_API_KEY", "")
    _llm_model = _get_str("LLM_MODEL", _get_str("OPENAI_MODEL", "gpt-6-luna"))
    _llm_max_tokens = _get_int("EXTERNAL_LLM_MAX_TOKENS", 127000)
    if _use_anthropic:
        _llm_url = _get_str("LLM_URL", "https://api.anthropic.com/v1")
        _llm_api_key = _get_str("ANTHROPIC_API_KEY", "")
        _llm_model = _get_str("LLM_MODEL", _get_str("ANTHROPIC_MODEL", "claude-haiku-5-5"))
    elif _use_external_ai:
        _llm_url = _get_str("LLM_URL", "http://127.0.0.1:8001/v1")
        _orch_api_key = _get_str("EXTERNAL_LLM_API_KEY", "not-needed")
        _llm_model = _get_str("EXTERNAL_LLM_MODEL", _get_str("LLM_MODEL", ""))

    return Settings(
        opensearch_host=_get_str("OPENSEARCH_HOST", Settings.opensearch_host),
        opensearch_port=_get_int("OPENSEARCH_PORT", Settings.opensearch_port),
        opensearch_user=_get_str("OPENSEARCH_USER", Settings.opensearch_user),
        opensearch_password=_get_str("OPENSEARCH_PASSWORD", Settings.opensearch_password),
        opensearch_disable_ssl_certs=_get_bool("OPENSEARCH_DISABLE_SSL_CERTS", Settings.opensearch_disable_ssl_certs),
        opensearch_index=_get_str("OPENSEARCH_FINANCIALS_INDEX", _get_str("OPENSEARCH_INDEX", Settings.opensearch_index)),
        embedding_model=_get_str("EMBEDDING_MODEL", Settings.embedding_model),
        rag_top_k=max(1, _get_int("RAG_TOP_K", Settings.rag_top_k)),
        rag_num_candidates=max(
            1,
            _get_int("RAG_NUM_CANDIDATES", Settings.rag_num_candidates),
        ),
        use_external_ai=_use_external_ai,
        use_openai=_use_openai,
        use_anthropic=_use_anthropic,
        orch_url=_orch_url.rstrip("/"),
        orch_api_key=_orch_api_key,
        orch_model=_orch_model,
        orch_max_tokens=_orch_max_tokens,
        orch_request_timeout=_get_float("ORCH_REQUEST_TIMEOUT", Settings.orch_request_timeout),
        llm_url=_llm_url.rstrip("/"),
        llm_api_key=_llm_api_key,
        llm_model=_llm_model,
        llm_max_tokens=_llm_max_tokens,
        llm_request_timeout=_get_float("LLM_REQUEST_TIMEOUT", Settings.llm_request_timeout),
        financials_mcp_host=_get_str(
            "FINANCIALS_MCP_HOST",
            Settings.financials_mcp_host,
        ),
        financials_mcp_port=_get_int(
            "FINANCIALS_MCP_PORT",
            Settings.financials_mcp_port,
        ),
        financials_mcp_url=_get_str(
            "FINANCIALS_MCP_URL",
            Settings.financials_mcp_url,
        ).rstrip("/"),
        finnhub_api_key=_get_str("FINNHUB_API_KEY", Settings.finnhub_api_key),
        finnhub_api_base=_get_str(
            "FINNHUB_API_BASE",
            Settings.finnhub_api_base,
        ).rstrip("/"),
        financials_agent_host=host,
        financials_agent_port=port,
        financials_agent_url=agent_url,
        mcp_call_timeout=_get_float("MCP_CALL_TIMEOUT", Settings.mcp_call_timeout),
        audit_log_path=_get_str("AUDIT_LOG_PATH", Settings.audit_log_path),
        release_checks_enabled=_get_bool(
            "RELEASE_CHECKS_ENABLED",
            Settings.release_checks_enabled,
        ),
        policy_checks_enabled=_get_bool(
            "POLICY_CHECKS_ENABLED",
            Settings.policy_checks_enabled,
        ),
        evidence_checks_enabled=_get_bool(
            "EVIDENCE_CHECKS_ENABLED",
            Settings.evidence_checks_enabled,
        ),
    )


__all__ = ["Settings", "load_settings"]

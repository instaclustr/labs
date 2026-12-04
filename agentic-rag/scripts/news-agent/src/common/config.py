# Copyright 2026 NetApp Instaclustr contributors. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Configuration loading for the governed News Agent demo."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass
class Settings:
    """Runtime settings shared by ingestion, MCP, A2A, and local model clients."""

    # OpenSearch historical-news corpus
    opensearch_host: str = "127.0.0.1"
    opensearch_port: int = 9200
    opensearch_user: str = ""
    opensearch_password: str = ""
    opensearch_disable_ssl_certs: bool = False
    opensearch_index: str = "agenticrag-technews-vector-chunks"

    # Embeddings and retrieval
    # use sentence-transformers/all-MiniLM-L6-v2 for systems without GPU acceleration
    # use Qwen/Qwen3-Embedding-0.6B for more production-like results
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    rag_top_k: int = 5
    rag_num_candidates: int = 5
    rag_max_chunks_per_source: int = 2
    evidence_snippet_max_chars: int = 1200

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

    # Bounded agent loop and verifier policy
    news_max_retries: int = 1
    require_llm_verifier: bool = True
    max_query_chars: int = 32768
    release_checks_enabled: bool = True
    policy_checks_enabled: bool = True
    evidence_checks_enabled: bool = True

    # Tavily MCP client/server
    tavily_api_key: str = ""
    tavily_mcp_url: str = "http://127.0.0.1:8765/mcp"
    tavily_mcp_host: str = "127.0.0.1"
    tavily_mcp_port: int = 8765
    tavily_mcp_path: str = "/mcp"
    web_search_max_results: int = 3
    web_search_timeout: float = 30.0
    web_search_default_time_range: str = "month"
    web_result_max_chars: int = 1400
    mcp_call_timeout: float = 30.0

    # Audit and observability
    audit_log_path: str = "./logs/news-agent-audit.jsonl"
    audit_include_query: bool = False

    # A2A server
    a2a_host: str = "0.0.0.0"
    a2a_port: int = 9001
    a2a_app_url: str = "http://127.0.0.1:9001"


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
    """Load settings from process environment and an optional ``.env`` file."""
    _load_dotenv(env_file)

    host = _get_str("A2A_HOST", Settings.a2a_host)
    port = _get_int("A2A_PORT", Settings.a2a_port)
    default_app_url = f"http://127.0.0.1:{port}" if host == "0.0.0.0" else f"http://{host}:{port}"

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
        _orch_url = _get_str("ORCH_URL", _get_str("EXTERNAL_ORCH_URL", Settings.orch_url))
        _orch_api_key = _get_str("ORCH_API_KEY", _get_str("EXTERNAL_ORCH_API_KEY", Settings.orch_api_key))
        _orch_model = _get_str("ORCH_MODEL", _get_str("EXTERNAL_ORCH_MODEL", Settings.orch_model))
        _orch_max_tokens = _get_int("ORCH_MAX_TOKENS", _get_int("EXTERNAL_ORCH_MAX_TOKENS", 4096))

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
        _llm_url = _get_str("LLM_URL", _get_str("EXTERNAL_LLM_URL", Settings.llm_url))
        _llm_api_key = _get_str("LLM_API_KEY", _get_str("EXTERNAL_LLM_API_KEY", Settings.llm_api_key))
        _llm_model = _get_str("LLM_MODEL", _get_str("EXTERNAL_LLM_MODEL", Settings.llm_model))
        _llm_max_tokens = _get_int("LLM_MAX_TOKENS", _get_int("EXTERNAL_LLM_MAX_TOKENS", 4096))

    return Settings(
        opensearch_host=_get_str("OPENSEARCH_HOST", Settings.opensearch_host),
        opensearch_port=_get_int("OPENSEARCH_PORT", Settings.opensearch_port),
        opensearch_user=_get_str("OPENSEARCH_USER", Settings.opensearch_user),
        opensearch_password=_get_str("OPENSEARCH_PASSWORD", Settings.opensearch_password),
        opensearch_disable_ssl_certs=_get_bool("OPENSEARCH_DISABLE_SSL_CERTS", Settings.opensearch_disable_ssl_certs),
        opensearch_index=_get_str("OPENSEARCH_NEWS_INDEX", _get_str("OPENSEARCH_INDEX", Settings.opensearch_index)),
        embedding_model=_get_str("EMBEDDING_MODEL", Settings.embedding_model),
        rag_top_k=_get_int("RAG_TOP_K", Settings.rag_top_k),
        rag_num_candidates=_get_int("RAG_NUM_CANDIDATES", Settings.rag_num_candidates),
        rag_max_chunks_per_source=_get_int("RAG_MAX_CHUNKS_PER_SOURCE", Settings.rag_max_chunks_per_source),
        evidence_snippet_max_chars=_get_int("EVIDENCE_SNIPPET_MAX_CHARS", Settings.evidence_snippet_max_chars),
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
        news_max_retries=_get_int("NEWS_MAX_RETRIES", Settings.news_max_retries),
        require_llm_verifier=_get_bool("REQUIRE_LLM_VERIFIER", Settings.require_llm_verifier),
        max_query_chars=_get_int("MAX_QUERY_CHARS", Settings.max_query_chars),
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
        tavily_api_key=_get_str("TAVILY_API_KEY", Settings.tavily_api_key),
        tavily_mcp_url=_get_str("TAVILY_MCP_URL", Settings.tavily_mcp_url),
        tavily_mcp_host=_get_str("TAVILY_MCP_HOST", Settings.tavily_mcp_host),
        tavily_mcp_port=_get_int("TAVILY_MCP_PORT", Settings.tavily_mcp_port),
        tavily_mcp_path=_get_str("TAVILY_MCP_PATH", Settings.tavily_mcp_path),
        web_search_max_results=_get_int("WEB_SEARCH_MAX_RESULTS", Settings.web_search_max_results),
        web_search_timeout=_get_float("WEB_SEARCH_TIMEOUT", Settings.web_search_timeout),
        web_search_default_time_range=_get_str("WEB_SEARCH_DEFAULT_TIME_RANGE", Settings.web_search_default_time_range),
        web_result_max_chars=_get_int("WEB_RESULT_MAX_CHARS", Settings.web_result_max_chars),
        mcp_call_timeout=_get_float("MCP_CALL_TIMEOUT", Settings.mcp_call_timeout),
        audit_log_path=_get_str("AUDIT_LOG_PATH", Settings.audit_log_path),
        audit_include_query=_get_bool("AUDIT_INCLUDE_QUERY", Settings.audit_include_query),
        a2a_host=host,
        a2a_port=port,
        a2a_app_url=_get_str("APP_URL", default_app_url).rstrip("/"),
    )


__all__ = ["Settings", "load_settings"]

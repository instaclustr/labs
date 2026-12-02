#!/usr/bin/env python3
"""Read-only task checks. Success certifies this scope, never answer quality."""
from __future__ import annotations

import contextlib
import importlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
TASKS = ("introduction", "news-agent", "financials-agent", "orchestrator-agent", "client")
EXPERTS = {
    "news-agent": ("News Agent", "technology_news_analysis", {"search_technology_news"}),
    "financials-agent": ("Financial Agent", "financial_search", {
        "resolve_public_symbol", "get_company_profile", "get_stock_quote",
        "get_company_metrics", "get_recent_quarterly_earnings", "get_earnings_calendar",
    }),
}
SCOPE = {
    "introduction": "Local configuration, Python and dependency checks only; no service, provider, embedding or answer verification.",
    "news-agent": "Read-only corpus metadata, A2A health/card and MCP tool discovery; no retrieval, provider calls, inference or answer verification.",
    "financials-agent": "Read-only corpus metadata, A2A health/card and MCP tool discovery; no retrieval, provider calls, inference or answer verification.",
    "orchestrator-agent": "Expert read-only availability and Orchestrator request rejection before routing; no delegation, inference or answer verification.",
    "client": "Client destination and expert read-only availability; no conversation, inference, answer or audit-persistence verification.",
}


def redact(value: object) -> str:
    text = str(value)
    for name, secret in os.environ.items():
        if any(part in name.upper() for part in ("KEY", "TOKEN", "SECRET", "PASSWORD", "_PASS")) and secret:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"(?i)(https?://)[^\s/@]+:[^\s/@]+@", r"\1[REDACTED]@", text)
    text = re.sub(r"(?i)(bearer\s+)\S+|\bsk-[\w-]+", "[REDACTED]", text)
    return text[:500]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def credential(value: object) -> bool:
    text = str(value or "").strip()
    return bool(text and text != "not-needed" and "<" not in text and "YOUR_" not in text.upper())


def check_config(settings: object, component: str) -> dict:
    for name in ("policy_checks_enabled", "evidence_checks_enabled", "release_checks_enabled"):
        require(getattr(settings, name) is True, f"Keep {name} enabled.")
    for role in ("orch", "llm"):
        require(bool(getattr(settings, role + "_model").strip()), f"Configure the {role} model.")
        base = urllib.parse.urlsplit(getattr(settings, role + "_url"))
        require(base.scheme in {"http", "https"} and bool(base.hostname) and not base.username and not base.password and not base.query and not base.fragment,
                f"Configure a credential-free {role} API base URL.")
        require(not base.path.rstrip("/").endswith(("/chat/completions", "/responses", "/messages")), f"Use the {role} base URL, without a completion route.")
        if settings.use_openai or settings.use_anthropic:
            key_name = "ANTHROPIC_API_KEY" if settings.use_anthropic else "OPENAI_API_KEY"
            require(credential(getattr(settings, role + "_api_key")), f"Configure {key_name}.")
    if component == "orchestrator-agent":
        host = settings.api_host if settings.api_host not in {"0.0.0.0", "::"} else "127.0.0.1"
        host = f"[{host}]" if ":" in host else host
        return {"url": f"http://{host}:{settings.api_port}", "news_url": settings.news_agent_url,
                "financial_url": settings.financial_agent_url}
    require(bool(settings.opensearch_host), "Configure OPENSEARCH_HOST.")
    local = settings.opensearch_host in {"localhost", "127.0.0.1", "::1"}
    if not local or settings.opensearch_user or settings.opensearch_password:
        require(credential(settings.opensearch_user) and credential(settings.opensearch_password), "Configure complete OpenSearch credentials.")
    news = component == "news-agent"
    require(credential(settings.tavily_api_key if news else settings.finnhub_api_key), "Configure TAVILY_API_KEY." if news else "Configure FINNHUB_API_KEY.")
    return {"url": settings.a2a_app_url if news else settings.financials_agent_url,
            "mcp_url": settings.tavily_mcp_url if news else settings.financials_mcp_url,
            "index": settings.opensearch_index}


def check_mapping(count: dict, mapping: dict, index: str, financial: bool, embedding_model: str = "") -> str:
    require(isinstance(count, dict) and isinstance(count.get("count"), int) and not isinstance(count["count"], bool) and count["count"] > 0,
            "No chunks in the configured corpus. Run this expert's ingest step on the workshop index.")
    require(isinstance(mapping, dict) and bool(mapping), "OpenSearch returned no index mapping.")
    entry = mapping.get(index, next(iter(mapping.values())) if len(mapping) == 1 else {})
    mappings = entry.get("mappings", {})
    require(mappings.get("_source", {}).get("enabled", True) is True, "Corpus _source must remain enabled for evidence retrieval.")
    props = mappings.get("properties", {})
    require(props.get("text", {}).get("type") == "text", "The workshop corpus requires a text field named text.")
    vector = props.get("embedding", {})
    dimension = vector.get("dimension")
    require(vector.get("type") == "knn_vector" and isinstance(dimension, int) and not isinstance(dimension, bool) and dimension > 0,
            "The corpus requires an embedding knn_vector with a positive dimension.")
    if embedding_model.lower() in {"sentence-transformers/all-minilm-l6-v2", "all-minilm-l6-v2"}:
        require(dimension == 384, "MiniLM requires 384-dimensional vectors; ingest into a fresh compatible index.")
    if financial:
        require(props.get("symbol", {}).get("type") == "keyword", "Financial corpus symbol must be a keyword field.")
    return f"Found {count['count']} chunks; embedding dimension {dimension}; text/source mappings present. Document content, query-model compatibility and retrieval were not tested."


def tool_names(result: object) -> set[str]:
    tools = result if isinstance(result, list) else result.get("tools") if isinstance(result, dict) else getattr(result, "tools", None)
    require(isinstance(tools, list), "MCP returned an invalid tool listing.")
    return {str(item.get("name", "") if isinstance(item, dict) else getattr(item, "name", "")) for item in tools}


def _worker(operation: str, component: str) -> None:
    """Isolate component imports: all three applications have a package named src."""
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            sys.path.insert(0, str(ROOT / "scripts" / component))
            module = "src.host_agent.config" if component == "orchestrator-agent" else "src.common.config"
            settings = importlib.import_module(module).load_settings()
            if operation == "config":
                result = check_config(settings, component)
            elif operation == "corpus":
                client = importlib.import_module("src.common.opensearch_client").create_client(settings)
                try:
                    client.transport.max_retries = 0
                    count = client.count(index=settings.opensearch_index, request_timeout=8)
                    mapping = client.indices.get_mapping(index=settings.opensearch_index, request_timeout=8)
                    result = check_mapping(count, mapping, settings.opensearch_index, component == "financials-agent", settings.embedding_model)
                finally:
                    client.close()
            elif operation == "mcp":
                config = check_config(settings, component)
                import asyncio
                from mcp import Client
                async def discover():
                    async with Client(config["mcp_url"]) as client:
                        return await client.list_tools()
                names = tool_names(asyncio.run(asyncio.wait_for(discover(), timeout=12)))
                require(EXPERTS[component][2].issubset(names), "MCP is missing required specialist tools.")
                result = "MCP session and required tool names verified; no tool was invoked."
            else:
                raise ValueError("Unknown verification operation.")
        payload = {"ok": True, "result": result}
    except Exception as exc:
        payload = {"ok": False, "error": redact(f"{type(exc).__name__}: {exc}")}
    print(json.dumps(payload))


def worker(operation: str, component: str) -> object:
    command = [sys.executable, "-c", "import runpy,sys; runpy.run_path(sys.argv[1])['_worker'](sys.argv[2],sys.argv[3])",
               str(Path(__file__).resolve()), operation, component]
    try:
        proc = subprocess.run(command, cwd=ROOT / "scripts" / component, capture_output=True, text=True, timeout=30)
        require(proc.returncode == 0, "Component inspection failed; inspect dependencies in the selected Python environment.")
        payload = json.loads(proc.stdout)
        require(isinstance(payload, dict) and payload.get("ok") is True, payload.get("error", "Component verification failed.") if isinstance(payload, dict) else "Invalid component result.")
        return payload["result"]
    except subprocess.TimeoutExpired:
        raise ValueError("Component verification exceeded its 30-second bound.") from None


def request_json(url: str, body: dict | None = None) -> tuple[int, dict]:
    parsed = urllib.parse.urlsplit(url)
    require(parsed.scheme in {"http", "https"} and bool(parsed.hostname) and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment,
            "Service URL must be HTTP(S) without embedded credentials or query parameters.")
    request = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        response = urllib.request.urlopen(request, timeout=8)
    except urllib.error.HTTPError as exc:
        response = exc
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ValueError("Service could not be reached within the request timeout.") from None
    with response:
        status, raw = response.code, response.read(1_000_001)
    require(len(raw) <= 1_000_000, "Service returned an oversized response.")
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Service did not return JSON.") from None
    require(isinstance(data, dict), "Service must return a JSON object.")
    return status, data


def health(base: str, component: str, index: str) -> str:
    status, data = request_json(base.rstrip("/") + "/health")
    require(status == 200 and data.get("status") == "ok" and data.get("agent") == EXPERTS[component][0], "Expert health response does not match the expected service.")
    require(data.get("historical_index") == index, "Running expert uses a different corpus than the inspected configuration; restart it with the intended environment.")
    return "Expected expert process and corpus configuration found; downstream health is checked separately."


def card(base: str, component: str) -> str:
    status, data = request_json(base.rstrip("/") + "/.well-known/agent-card.json")
    interfaces = data.get("supportedInterfaces", data.get("supported_interfaces", []))
    require(status == 200 and isinstance(interfaces, list) and len(interfaces) == 1, "Expected one advertised A2A interface.")
    entry = interfaces[0]
    require(isinstance(entry, dict) and entry.get("protocolBinding", entry.get("protocol_binding")) == "JSONRPC" and entry.get("protocolVersion", entry.get("protocol_version")) == "1.0", "Expected A2A 1.0 JSONRPC.")
    require(str(entry.get("url", "")).rstrip("/") == base.rstrip("/"), "Agent Card URL differs from the endpoint being verified.")
    skills = data.get("skills", [])
    require(isinstance(skills, list) and any(isinstance(s, dict) and s.get("id") == EXPERTS[component][1] for s in skills), "Agent Card is missing the expected specialist skill.")
    return "A2A 1.0 JSONRPC card and expected specialist skill verified; no task was submitted."


def orchestrator(base: str) -> str:
    status, data = request_json(base.rstrip("/") + "/v1/chat/completions", {
        "messages": [{"role": "user", "content": "Protocol readiness check."}], "stream": True,
    })
    error = data.get("error", {})
    require(status == 400 and isinstance(error, dict) and error.get("code") == "streaming_not_supported",
            "Expected the Orchestrator's streaming_not_supported rejection before routing.")
    return "The Orchestrator rejected streaming before routing; no inference or specialist delegation was requested."


def dependencies() -> str:
    require(sys.version_info[:2] == (3, 12), "Use the workshop Python 3.12 environment.")
    for name in ("dotenv", "pydantic", "openai", "anthropic", "a2a", "mcp", "opensearchpy", "flask", "httpx", "uvicorn"):
        importlib.import_module(name)
    for name, version in re.findall(r"^([\w.-]+)(?:\[[^\]]+\])?==([^;\s]+)\s*$", (ROOT / "support" / "requirements.txt").read_text(), re.M):
        require(importlib.metadata.version(name) == version, f"Install the declared {name} version from support/requirements.txt.")
    return "Python 3.12, core runtime imports and exact dependency pins checked; ML inference and package-range resolution were not tested."


def verify(task: str, *, corpus_only: bool = False) -> dict:
    if corpus_only:
        require(task in EXPERTS, "Corpus-only verification requires a specialist task.")
    scope = ("Read-only index count and mapping; no service, model, or tool calls. Model identity and retrieval quality are not established."
             if corpus_only else SCOPE[task])
    report = {"ok": True, "task": task, "scope": scope, "checks": [], "errors": []}
    def check(name, operation):
        try:
            value = operation()
            report["checks"].append({"name": name, "status": "passed", "detail": "Configuration is present; credentials were not contacted." if isinstance(value, dict) else redact(value)})
            return value
        except Exception as exc:
            detail = redact(f"{type(exc).__name__}: {exc}")
            report["ok"] = False
            report["checks"].append({"name": name, "status": "failed", "detail": detail})
            report["errors"].append({"check": name, "message": detail})
            return None
    def expert(component, endpoint=None):
        config = check(component + "/configuration", lambda: worker("config", component))
        if config is None:
            return
        base = endpoint or config["url"]
        check(component + "/health", lambda: health(base, component, config["index"]))
        check(component + "/card", lambda: card(base, component))
        check(component + "/corpus", lambda: worker("corpus", component))
        check(component + "/mcp", lambda: worker("mcp", component))
    if corpus_only:
        check(task + "/corpus", lambda: worker("corpus", task))
    elif task == "introduction":
        check("python-and-dependencies", dependencies)
        for component in (*EXPERTS, "orchestrator-agent"):
            check(component + "/configuration", lambda component=component: worker("config", component))
    elif task in EXPERTS:
        expert(task)
    else:
        config = check("orchestrator-agent/configuration", lambda: worker("config", "orchestrator-agent"))
        if config is not None:
            base = "http://127.0.0.1:10000" if task == "client" else config["url"]
            check("orchestrator-agent/protocol", lambda: orchestrator(base))
            expert("news-agent", config["news_url"])
            expert("financials-agent", config["financial_url"])
    return report


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    corpus_only = len(args) == 2 and args[1] == "--corpus-only"
    task = args[0] if (len(args) == 1 or corpus_only) and args[0] in TASKS else "unknown"
    try:
        require(task != "unknown", "Provide one task: " + " | ".join(TASKS))
        # Each isolated source loader resolves its own component/root .env.
        # Preloading the root here would override component-specific settings.
        report = verify(task, corpus_only=corpus_only)
    except Exception as exc:
        report = {"ok": False, "task": task, "scope": SCOPE.get(task, "No checks performed."), "checks": [], "errors": [{"check": "setup", "message": redact(f"{type(exc).__name__}: {exc}")}]}
    print(json.dumps(report, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

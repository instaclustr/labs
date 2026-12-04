# Copyright 2026 NetApp Instaclustr contributors. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

#!/usr/bin/env python3
"""Validate Task 1 without starting agents or changing application source.

Default: check Python/packages, source configuration and small model completions.
Hosted model checks can incur charges. Capture the actual
SDK parameters in isolated subprocesses before testing provider compatibility.
Use --skip-models for an explicitly INCOMPLETE, infrastructure-only check.
Use --inspect-model-requests to inspect loaded source paths and request fields
without infrastructure checks or paid calls. Inspection also returns INCOMPLETE.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

COMPONENTS = ("scripts/news-agent", "scripts/financials-agent", "scripts/orchestrator-agent")
SCRIPT_DIR = Path(__file__).resolve().parent

# During inspection a capture-only SDK client stops before any network operation.
# Separate interpreters prevent the three projects' `src` packages from colliding.
MODEL_WORKER = r'''
import asyncio, dataclasses, hashlib, importlib, json, logging, os, sys
from pathlib import Path
logging.disable(logging.CRITICAL)
sys.path.insert(0, os.getcwd())
component = sys.argv[1]
config_module = 'src.host_agent.config' if component == 'scripts/orchestrator-agent' else 'src.common.config'
settings = importlib.import_module(config_module).load_settings()
if len(sys.argv) > 2:
    # Probe in the same component environment so credentials loaded from its
    # optional dotenv file never have to leave the worker.
    sys.path.insert(0, str(Path(sys.argv[2]).parent))
    from validate_setup import model_probe, redact
    options = json.load(sys.stdin)
    role = options.pop('role')
    try:
        detail = model_probe(getattr(settings, role + '_url'), getattr(settings, role + '_api_key'),
                             anthropic=settings.use_anthropic, **options)
        print(json.dumps({'detail': detail}))
    except Exception as exc:
        print(json.dumps({'error': redact(f'{type(exc).__name__}: {exc}')}))
    sys.exit(0)
config = dataclasses.asdict(settings)
for name in list(config):
    if 'key' in name or 'password' in name:
        value = str(config.pop(name))
        config[name + '_sha256'] = hashlib.sha256(value.encode()).hexdigest()
        if name in ('orch_api_key', 'llm_api_key'):
            config[name + '_configured'] = bool(value and value != 'not-needed' and '<' not in value and 'YOUR_' not in value.upper())
# A local capture never authenticates. Preserve the source request shape
# even when the selected hosted account has no credential.
settings = dataclasses.replace(settings, orch_api_key='inspection-only', llm_api_key='inspection-only')

class Captured(BaseException):
    def __init__(self, kwargs, source):
        self.kwargs = kwargs
        self.source = source
class CaptureClient:
    async def create(self, **kwargs):
        caller = sys._getframe(1)
        path = Path(caller.f_code.co_filename).resolve()
        source = {'path': str(path), 'line': caller.f_lineno,
                  'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        raise Captured(kwargs, source)
    async def close(self): pass
class CaptureMessages(CaptureClient):
    def __init__(self, **kwargs): self.messages = self
class CaptureChat(CaptureClient):
    def __init__(self, **kwargs): self.chat = self; self.completions = self
def unexpected_provider(**kwargs):
    raise RuntimeError("Agent used a different SDK than its selected provider.")
import anthropic, openai
anthropic.AsyncAnthropic = CaptureMessages if settings.use_anthropic else unexpected_provider
openai.AsyncOpenAI = unexpected_provider if settings.use_anthropic else CaptureChat
calls = []
async def capture(label, role, coroutine):
    try:
        await coroutine
    except Captured as result:
        params = dict(result.kwargs)
        params.pop('messages', None)
        params.pop('system', None)
        calls.append({'label': label, 'role': role, 'params': params, 'source': result.source})
    else:
        raise RuntimeError('Expected an SDK call from ' + label)
async def main():
    messages = [{'role': 'user', 'content': 'Setup probe.'}]
    if component == 'scripts/news-agent':
        from src.news_agent.llm import LocalModelGateway
        gateway = LocalModelGateway(settings)
        await capture('planning/verification', 'orch', gateway.orchestrator_completion(messages))
        await capture('synthesis', 'llm', gateway.generator_completion(messages))
    elif component == 'scripts/financials-agent':
        from src.financials_agent.llm import OpenAIModelGateway
        from src.financials_agent.models import FinancialPlan
        gateway = OpenAIModelGateway(settings)
        plan = FinancialPlan()
        await capture('planning', 'orch', gateway.plan('Setup probe.', plan))
        await capture('verification', 'orch', gateway.verify('Setup probe.', 'Probe.', []))
        await capture('synthesis', 'llm', gateway.synthesize('Setup probe.', plan, [], 'setup-probe'))
    else:
        from src.host_agent.llm_client import NemotronOrchestrator
        from src.host_agent.models import RoutingPlan
        gateway = NemotronOrchestrator(settings)
        await capture('planning/completion', 'orch', gateway._structured_call(
            purpose='setup_probe', system_prompt='Setup probe.', user_payload={}, schema=RoutingPlan))
        await capture('synthesis', 'llm', gateway.synthesize_combined(
            company='', user_query='Setup probe.', specialists=[], guidance='', validator=lambda _: None))
asyncio.run(main())
print(json.dumps({'config': config, 'calls': calls}))
'''


class CheckError(RuntimeError):
    """An actionable validation failure."""


@dataclass
class Result:
    name: str
    status: str
    detail: str


def redact(value: object) -> str:
    text = str(value)
    for name, secret in os.environ.items():
        upper = name.upper()
        credential = any(part in upper for part in ("API_KEY", "PASSWORD", "SECRET")) or upper.endswith("_TOKEN") or upper == "TOKEN"
        if credential and len(secret) >= 4:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"\bsk-[A-Za-z0-9_-]+", "[REDACTED]", text)
    text = re.sub(r"(?i)(bearer\s+)\S+", r"\1[REDACTED]", text)
    return text[:1800]


def validate_base_url(value: str, *, compatible: bool = False) -> str:
    parsed = urllib.parse.urlsplit(value)
    allow_http = compatible or parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if not parsed.hostname or not (parsed.scheme == "https" or (parsed.scheme == "http" and allow_http)):
        raise CheckError("Use a complete HTTPS model URL, or HTTP for a compatible or loopback endpoint.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise CheckError("Keep credentials and query parameters out of model base URLs.")
    if parsed.path.rstrip("/").endswith(("/chat/completions", "/responses", "/messages")):
        raise CheckError("Supply the API base URL without the completion route.")
    return value.rstrip("/")


def json_request(url: str, *, method: str = "GET", payload: Any = None,
                 timeout: float = 10.0) -> Any:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
    # Container-local traffic must not go through a host's corporate HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(4_000_001)
        if len(raw) > 4_000_000:
            raise CheckError("Unexpectedly large JSON response.")
        return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read(2500).decode(errors="replace")
        raise CheckError(f"HTTP {exc.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise CheckError(str(exc)) from None


def wait_json(url: str, ready: Callable[[Any], bool], *, seconds: float,
              timeout: float = 10.0) -> Any:
    deadline = time.monotonic() + seconds
    last_error = "Service is not ready."
    while True:
        try:
            data = json_request(url, timeout=min(timeout, max(1.0, deadline - time.monotonic())))
            if ready(data):
                return data
            last_error = "Endpoint replied, but its reported health is not ready."
        except CheckError as exc:
            last_error = str(exc)
        if time.monotonic() >= deadline:
            raise CheckError(last_error)
        time.sleep(min(2.0, max(0.0, deadline - time.monotonic())))


def cluster_ready(data: Any) -> bool:
    return isinstance(data, dict) and data.get("status") in {"green", "yellow"} and not data.get("timed_out", False)


def dashboards_ready(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    overall = data.get("status", {}).get("overall", {})
    return overall.get("level") == "available" or overall.get("state") == "green"


def check_dependency_consistency() -> str:
    """Check the current interpreter, including unseeded uv virtual environments."""
    if importlib.util.find_spec("pip") is not None:
        command = [sys.executable, "-m", "pip", "check"]
        checker = "pip"
    elif uv := shutil.which("uv"):
        # uv is a standalone executable, not necessarily an installed Python module.
        # Keep sys.executable as-is: resolving a venv symlink can select base Python.
        command = [uv, "pip", "check", "--python", sys.executable]
        checker = "uv"
    else:
        raise CheckError(
            "No dependency checker is available in the active Python environment. "
            "Install pip with python -m ensurepip --upgrade, then rerun the validator."
        )
    completed = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if completed.returncode:
        # A nonzero exit is a genuine failed check, not a reason to switch tools.
        detail = "\n".join(part.strip() for part in (completed.stdout, completed.stderr) if part.strip())
        raise CheckError(f"{checker} dependency check failed: " + (detail or f"exit {completed.returncode}"))
    return checker


def check_dependencies(requirements: Path) -> str:
    from packaging.requirements import Requirement
    missing = []
    for line in requirements.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        req = Requirement(line)
        if req.marker and not req.marker.evaluate():
            continue
        try:
            actual = importlib.metadata.version(req.name)
            if actual not in req.specifier:
                missing.append(f"{req.name} {actual} does not satisfy {req.specifier}")
        except importlib.metadata.PackageNotFoundError:
            missing.append(f"{req.name} is missing")
    if missing:
        raise CheckError("; ".join(missing))
    checker = check_dependency_consistency()
    # Metadata alone does not prove that native extension imports work.
    imports = "import torch,numpy,sentence_transformers,openai,anthropic,opensearchpy,mcp,a2a; from asgiref.sync import async_to_sync"
    completed = subprocess.run([sys.executable, "-c", imports], capture_output=True,
                               text=True, timeout=180)
    if completed.returncode:
        raise CheckError("Dependency import failed: " + completed.stderr[-1400:])
    return f"Requested versions, {checker} dependency consistency, ML imports, and Flask async support passed."


def component_worker(repo: Path, component: str, probe: dict[str, Any] | None = None) -> dict[str, Any]:
    command = [sys.executable, "-c", MODEL_WORKER, component]
    if probe is not None:
        command.append(str(Path(__file__).resolve()))
    completed = subprocess.run(command, input=json.dumps(probe), cwd=repo / component,
                               capture_output=True, text=True, timeout=(probe["timeout"] if probe else 0) + 45)
    if completed.returncode:
        raise CheckError("Source/configuration inspection failed: " + completed.stderr[-1400:])
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        raise CheckError("Source inspection did not return its expected JSON contract.") from None
    if "error" in result:
        raise CheckError(result["error"])
    return result


def check_vector_roundtrip(base: str) -> str:
    index = "lab-validation-" + uuid.uuid4().hex
    created = False
    try:
        body = {
            "settings": {"index.knn": True, "number_of_shards": 1, "number_of_replicas": 0},
            "mappings": {"properties": {"vector": {
                "type": "knn_vector", "dimension": 3,
                "method": {"name": "hnsw", "engine": "lucene", "space_type": "cosinesimil"}
            }}}
        }
        json_request(f"{base}/{index}", method="PUT", payload=body)
        created = True
        json_request(f"{base}/{index}/_doc/probe?refresh=true", method="PUT",
                     payload={"vector": [1.0, 0.0, 0.0]})
        answer = json_request(f"{base}/{index}/_search", method="POST",
                              payload={"size": 1, "query": {"knn": {"vector": {"vector": [1.0, 0.0, 0.0], "k": 1}}}})
        if not any(hit.get("_id") == "probe" for hit in answer.get("hits", {}).get("hits", [])):
            raise CheckError("The k-NN query did not return its inserted test document.")
    finally:
        if created:
            try:
                json_request(f"{base}/{index}", method="DELETE")
            except CheckError as exc:
                raise CheckError(f"Could not delete temporary index {index}: {exc}") from None
    return "Created, indexed, queried, and deleted a temporary Lucene HNSW cosine index."


def resolve_repo_dir(explicit: Path | None) -> Path:
    """Resolve the source tree after loading any requested environment file."""
    if explicit is not None:
        return explicit.expanduser().resolve()
    configured = os.environ.get("LAB_REPO_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    adjacent = SCRIPT_DIR.parent
    if all((adjacent / name / "Makefile").is_file() for name in COMPONENTS):
        return adjacent.resolve()
    return Path.cwd().resolve()


def validate_model_params(base: str, params: dict[str, Any]) -> None:
    """Check the captured SDK request before it can be sent to a provider."""
    extra_body = params.get("extra_body") or {}
    for name in ("temperature", "top_p"):
        if name in params or name in extra_body:
            raise CheckError(f"Remove {name} from the inference request. All profiles use the model's sampling defaults.")
    fields = [name for name in ("max_tokens", "max_completion_tokens") if name in params]
    if len(fields) > 1:
        raise CheckError("The application supplied both token-limit fields; send only one.")
    for name in fields:
        value = params[name]
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise CheckError(f"Configured {name} must be a positive integer.")


def request_profile_detail(call: dict[str, Any]) -> str:
    """Show call-site provenance and allowlisted, non-credential parameters."""
    source = call.get("source", {})
    safe_names = ("model", "max_tokens", "max_completion_tokens", "reasoning_effort")
    params = {name: call["params"][name] for name in safe_names if name in call["params"]}
    return (
        f"{source.get('path', '<unknown>')}:{source.get('line', '?')}; "
        f"sha256={source.get('sha256', '<unknown>')}; "
        f"params={json.dumps(params, sort_keys=True)}"
    )


def model_probe(base: str, key: str, params: dict[str, Any], *, tokens: int,
                full_limits: bool, timeout: float, anthropic: bool = False) -> str:
    validate_model_params(base, params)
    body = dict(params)
    # Preserve the source request's token field and cap the readiness probe.
    for field in ("max_tokens", "max_completion_tokens"):
        if field in body and not full_limits:
            body[field] = min(int(body[field]), tokens)
    instruction = "This is a connectivity check. Return a brief final answer without explanation."
    body["messages"] = [{"role": "user", "content": "Reply with the word READY."}]
    if anthropic:
        from anthropic import Anthropic
        body["system"] = instruction
        with Anthropic(base_url=base.rstrip("/").removesuffix("/v1"), api_key=key, timeout=timeout, max_retries=0) as client:
            response = client.messages.create(**body)
        content = "".join(block.text for block in response.content if block.type == "text")
        exhausted = response.stop_reason == "max_tokens"
    else:
        from openai import OpenAI
        body["messages"].insert(0, {"role": "system", "content": instruction})
        with OpenAI(base_url=base, api_key=key or "not-needed", timeout=timeout, max_retries=0) as client:
            response = client.chat.completions.create(**body)
        if not response.choices:
            raise CheckError("Provider returned no choices.")
        content = response.choices[0].message.content
        exhausted = response.choices[0].finish_reason == "length"
    if not isinstance(content, str) or not content.strip():
        raise CheckError("Provider returned no final text. A reasoning model may need a larger --max-probe-tokens budget.")
    if exhausted:
        raise CheckError("Probe hit its token ceiling; increase --max-probe-tokens and rerun before advancing.")
    return "Received nonempty final text using the source client's request parameters."


def check_embeddings(repo: Path, timeout: float) -> str:
    code = (
        "import sys; sys.path.insert(0,'.'); import numpy as np; "
        "from src.common.config import load_settings; from src.common.embeddings import EmbeddingModel; "
        "m=EmbeddingModel(load_settings()); v=m.encode(['Workshop readiness check.'])[0]; "
        "assert v.ndim==1 and len(v)>0 and np.isfinite(v).all(); "
        "assert abs(float(np.linalg.norm(v))-1.0)<0.01; "
        "print('Embedding dimension:', len(v))"
    )
    process = subprocess.run([sys.executable, "-c", code], cwd=repo / "scripts/news-agent",
                             capture_output=True, text=True, timeout=timeout)
    if process.returncode:
        raise CheckError("Embedding inference failed: " + process.stderr[-1400:])
    return process.stdout.strip() + "; finite, normalized vector from the repository's embedding wrapper."


class Validator:
    def __init__(self) -> None:
        self.results: list[Result] = []
        self.incomplete = False

    def record(self, name: str, status: str, detail: object) -> None:
        result = Result(name, status, redact(detail))
        self.results.append(result)
        print(f"[{status}] {name}: {result.detail}", flush=True)

    def run(self, name: str, operation: Callable[[], str]) -> bool:
        try:
            self.record(name, "PASS", operation())
            return True
        except Exception as exc:
            self.record(name, "FAIL", f"{type(exc).__name__}: {exc}")
            return False

    def exit_code(self) -> int:
        if any(row.status == "FAIL" for row in self.results):
            return 1
        return 2 if self.incomplete else 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo-dir", type=Path, help="Source tree to validate. Defaults to LAB_REPO_DIR, then the tree beside this script, then the current directory.")
    parser.add_argument("--inspect-model-requests", action="store_true", help="Only inspect source paths and request fields; no infrastructure checks or paid calls. Returns 2 when inspection succeeds (readiness remains incomplete).")
    parser.add_argument("--env-file", type=Path, help="Native mode: load provider variables without overriding shell exports.")
    parser.add_argument("--native", action="store_true", help="Run in a host Python environment; no lab container expected.")
    parser.add_argument("--skip-models", action="store_true", help="No billable API calls. Returns 2 when otherwise healthy (incomplete).")
    parser.add_argument("--check-embeddings", action="store_true", help="Download/cache the embedding model and run local inference.")
    parser.add_argument("--full-model-limits", action="store_true", help="Send configured token ceilings; potentially expensive. Default caps probes.")
    parser.add_argument("--max-probe-tokens", type=int, default=512)
    parser.add_argument("--wait-seconds", type=float, default=180)
    parser.add_argument("--model-timeout", type=float, default=120)
    parser.add_argument("--embedding-timeout", type=float, default=900)
    parser.add_argument("--json-report", type=Path, help="Write a redacted report with owner-only permissions where supported.")
    args = parser.parse_args()
    if args.max_probe_tokens < 16 or min(args.wait_seconds, args.model_timeout, args.embedding_timeout) <= 0:
        parser.error("Timeouts must be positive and --max-probe-tokens must be at least 16.")
    return args


def finish_validation(validator: Validator, json_report: Path | None,
                      summary: str, *, scope: str = "task-1") -> int:
    """Print a summary and optionally write the same redacted report contract."""
    code = validator.exit_code()
    print("\n" + summary)
    if json_report:
        report = {"scope": scope, "exit_code": code, "summary": summary,
                  "results": [asdict(result) for result in validator.results]}
        try:
            fd = os.open(json_report, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                os.fchmod(fd, 0o600)
            except (AttributeError, OSError):
                pass
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(report, stream, indent=2)
                stream.write("\n")
        except OSError as exc:
            print("[FAIL] Could not write report: " + redact(exc), file=sys.stderr)
            return 1
    return code


def main() -> int:
    args = parse_args()
    if args.env_file:
        from dotenv import load_dotenv
        if not args.env_file.is_file():
            print("[FAIL] Environment file not found.", file=sys.stderr)
            return 1
        load_dotenv(args.env_file, override=False)
    repo = resolve_repo_dir(args.repo_dir)
    validator = Validator()
    validator.record("Validator source", "INFO", str(Path(__file__).resolve()))
    validator.record("Repository source", "INFO", str(repo))
    if args.inspect_model_requests:
        validator.incomplete = True
        for component in COMPONENTS:
            try:
                snap = component_worker(repo, component)
                for call in snap["calls"]:
                    name = component + "/" + call["label"]
                    validator.record(name + " request", "INFO", request_profile_detail(call))
                    base = snap["config"][call["role"] + "_url"]
                    try:
                        validate_model_params(base, call["params"])
                        validator.record(name + " inspection", "PASS", "Request captured; no inference call was made.")
                    except CheckError as exc:
                        validator.record(name + " inspection", "FAIL", exc)
            except Exception as exc:
                validator.record(component + " source inspection", "FAIL", exc)
        summary = (
            "INCOMPLETE - source inspection passed; infrastructure and inference were not tested"
            if validator.exit_code() == 2 else "NOT READY - resolve source inspection failures"
        )
        return finish_validation(validator, args.json_report, summary, scope="model-request-inspection")
    validator.record("Scope", "INFO", "Task 1 readiness only; no specialist, MCP, or Orchestrator service is expected yet.")
    if sys.version_info[:2] == (3, 12):
        validator.record("Python", "PASS", f"{platform.python_version()} on {platform.system()}/{platform.machine()}")
    else:
        validator.record("Python", "FAIL", f"Expected Python 3.12; found {platform.python_version()}.")
    for command in ("git", "make"):
        validator.record(command, "PASS" if shutil.which(command) else "FAIL", "Available." if shutil.which(command) else "Command is missing.")
    validator.run("Dependencies", lambda: check_dependencies(SCRIPT_DIR / "requirements.txt"))
    missing = [part for part in COMPONENTS if not (repo / part / "Makefile").is_file()]
    validator.record("Repository", "FAIL" if missing else "PASS", "Missing components: " + ", ".join(missing) if missing else f"All three component Makefiles exist at {repo}.")
    snapshots: dict[str, Any] = {}
    if not missing:
        for component in COMPONENTS:
            try:
                snap = component_worker(repo, component)
                cfg = snap["config"]
                for call in snap["calls"]:
                    validator.record(component + "/" + call["label"] + " request", "INFO", request_profile_detail(call))
                    validate_model_params(cfg[call["role"] + "_url"], call["params"])
                    if call["params"].get("model") != cfg[call["role"] + "_model"]:
                        raise CheckError(f"{call['label']} request uses a different model than its configured role.")
                if not all(cfg.get(name) is True for name in ("policy_checks_enabled", "evidence_checks_enabled", "release_checks_enabled")):
                    raise CheckError("Policy, evidence, and release checks must all remain enabled.")
                for role in ("orch", "llm"):
                    validate_base_url(cfg[role + "_url"], compatible=cfg["use_external_ai"])
                    if not cfg[role + "_model"]:
                        raise CheckError(f"{role} model name is empty.")
                    if not args.skip_models and not cfg["use_external_ai"] and not cfg[role + "_api_key_configured"]:
                        key_name = "ANTHROPIC_API_KEY" if cfg["use_anthropic"] else "OPENAI_API_KEY"
                        raise CheckError(f"Set {key_name} for the selected inference provider.")
                snapshots[component] = snap
                provider = "Anthropic" if cfg["use_anthropic"] else "OpenAI" if cfg["use_openai"] else "OpenAI-compatible"
                validator.record(component + " configuration", "PASS",
                                 f"{provider}. ORCH={cfg['orch_model']} at {cfg['orch_url']}; LLM={cfg['llm_model']} at {cfg['llm_url']}; all governance checks enabled.")
            except Exception as exc:
                validator.record(component + " configuration", "FAIL", exc)

    # Switched to Instaclustr instance
    # host = os.environ.get("OPENSEARCH_HOST", "127.0.0.1" if args.native else "opensearch-single")
    # port = os.environ.get("OPENSEARCH_PORT", "9200")
    # base = f"{'https' if env_true('OPENSEARCH_SSL') else 'http'}://{host}:{port}"
    # for component in ("scripts/news-agent", "scripts/financials-agent"):
    #     cfg = snapshots.get(component, {}).get("config", {})
    #     if cfg and (cfg["opensearch_host"] != host or str(cfg["opensearch_port"]) != port or cfg["opensearch_ssl"] != env_true("OPENSEARCH_SSL")):
    #         validator.record(component + " OpenSearch target", "FAIL", "Agent configuration does not match the OpenSearch address being validated.")
    # def opensearch_check() -> str:
    #     health = wait_json(base + "/_cluster/health", cluster_ready, seconds=args.wait_seconds)
    #     info = json_request(base)
    #     version = info.get("version", {}).get("number")
    #     if version != "3.9.0":
    #         raise CheckError(f"Expected OpenSearch 3.9.0, received {version!r}.")
    #     return f"{base}; version {version}; cluster {health['status']}. Yellow is acceptable for a single-node lab."
    # os_ok = validator.run("OpenSearch", opensearch_check)
    # if os_ok:
    #     validator.run("OpenSearch vector read/write", lambda: check_vector_roundtrip(base))
    # dashboard_base = os.environ.get("OPENSEARCH_DASHBOARDS_URL", "http://127.0.0.1:5601" if args.native else "http://opensearch-single-dashboards:5601").rstrip("/")
    # def dashboard_check() -> str:
    #     data = wait_json(dashboard_base + "/api/status", dashboards_ready, seconds=args.wait_seconds)
    #     version = data.get("version", {}).get("number")
    #     if version != "3.9.0":
    #         raise CheckError(f"Expected Dashboards 3.9.0, received {version!r}.")
    #     return "Dashboards 3.9.0 reports available/green, including its OpenSearch connection."
    # validator.run("OpenSearch Dashboards", dashboard_check)
    # if args.native:
    #     validator.record("User container", "SKIP", "Not applicable to native Python mode.")
    # else:
    #     def runtime_check() -> str:
    #         url = os.environ.get("LAB_HEALTH_URL", "http://lab:8088/healthz")
    #         data = wait_json(url, lambda d: d.get("service") == "agentic-lab" and d.get("status") == "ok" and d.get("repository_ready") is True, seconds=args.wait_seconds)
    #         if not str(data.get("python", "")).startswith("3.12."):
    #             raise CheckError("User container readiness endpoint reports an unexpected Python version.")
    #         return "User container is reachable through network DNS and its workspace is ready."
    #     validator.run("User container", runtime_check)

    if args.skip_models:
        validator.incomplete = True
        validator.record("Model calls", "SKIP", "Requested --skip-models. Inference has not been validated; exit code is 2 unless another check fails.")
    else:
        validator.record("Model probe budget", "INFO", "Configured token ceilings will be sent (potentially high cost)." if args.full_model_limits else f"At most {args.max_probe_tokens} output/reasoning tokens per distinct request profile; paid calls, no retries.")
        profiles: dict[str, dict[str, Any]] = {}
        for component, snap in snapshots.items():
            cfg = snap["config"]
            for call in snap["calls"]:
                role, params = call["role"], call["params"]
                try:
                    url = cfg[role + "_url"]
                    identity = json.dumps([cfg["use_anthropic"], url, cfg[role + "_api_key_sha256"], params], sort_keys=True)
                    item = profiles.setdefault(identity, {"component": component, "role": role, "params": params, "labels": []})
                    item["labels"].append(component + "/" + call["label"])
                except Exception as exc:
                    validator.record(component + "/" + call["label"], "FAIL", exc)
        for item in profiles.values():
            name = "Model: " + ", ".join(item["labels"])
            probe = dict(role=item["role"], params=item["params"], tokens=args.max_probe_tokens,
                         full_limits=args.full_model_limits, timeout=args.model_timeout)
            validator.run(name, lambda: component_worker(repo, item["component"], probe)["detail"])
        if not profiles:
            validator.record("Model request profiles", "FAIL", "No valid application request profiles were available to test.")
        elif not args.full_model_limits:
            validator.record("Full output ceilings", "WARN", "Small probes verify request compatibility, not every provider's configured maximum output budget. See --full-model-limits.")

    if args.check_embeddings and not missing:
        validator.run("Local embedding inference", lambda: check_embeddings(repo, args.embedding_timeout))
    else:
        validator.record("Embedding model download", "SKIP", "Optional. Add --check-embeddings to cache weights and test local inference before Task 2.")
    validator.record("Later-task services", "SKIP", "News, Financials, Orchestrator, Tavily MCP, Finnhub MCP, and real corpus ingestion are deliberately not tested in Task 1.")
    code = validator.exit_code()
    summary = "READY FOR TASK 2" if code == 0 else "INCOMPLETE - run the model checks before continuing" if code == 2 else "NOT READY - resolve failed checks and rerun"
    return finish_validation(validator, args.json_report, summary)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nValidation interrupted.", file=sys.stderr)
        raise SystemExit(130)

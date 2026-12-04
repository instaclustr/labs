# Introduction: execution and configuration reference

The [introduction task](../tasks/introduction.md) runs Python on your laptop. By default, start local OpenSearch and Dashboards with Podman or Docker Compose and keep both running through Task 5. Alternatively, connect to an existing [Instaclustr](https://www.instaclustr.com/) OpenSearch instance without starting local containers. For hosted inference, export one provider key: `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. OpenAI is the default when both keys are present and no provider is explicitly selected. For on-device Qwen and Nemotron inference, use the [local model guide](NATIVE_SETUP.md). For a hosted Chat Completions endpoint, see [OpenAI-compatible providers](OPENAI_COMPATIBLE.md).

| Interface | Canonical source | Meaning |
| --- | --- | --- |
| CLI runtime, tasks and lifecycle | [insta.yaml](../insta.yaml) | The managed CLI uses Python 3.12, provisions or attaches to OpenSearch, and starts the five application services on `insta up`. |
| OpenSearch deployment | [deploy-opensearch.json](../deploy-opensearch.json) | Instaclustr request consumed by the existing CLI's OpenSearch provider. |
| Task navigation | [lab.json](lab.json) | Five human task pages and their focused references. |
| Host configuration | [OpenAI example](../scripts/introduction/.env.openai.example), [Anthropic example](../scripts/introduction/.env.anthropic.example) | Each example lists credentials for one inference provider and the specialists’ live tools. A lab-root `.env` is optional. |
| Provider selection and model calls | [News](../scripts/news-agent/src/common/config.py), [Financials](../scripts/financials-agent/src/common/config.py), [Orchestrator](../scripts/orchestrator-agent/src/host_agent/config.py), [News client](../scripts/news-agent/src/common/inference_client.py), [Financials client](../scripts/financials-agent/src/common/inference_client.py), [Orchestrator client](../scripts/orchestrator-agent/src/host_agent/inference_client.py) | Each agent selects its provider and role models. Each local client sends the request using the selected API. |
| Laptop infrastructure | [Compose](../scripts/introduction/docker-compose.yaml) | OpenSearch listens on `127.0.0.1:9200` and Dashboards on `127.0.0.1:5601`. |
| Read-only verifier | [verify_runtime.py](../support/verify_runtime.py) | Checks the named task's configuration and dependencies. For an expert, `--corpus-only` checks its index count and mapping independently of the services. |
| Model validator | [validate_setup.py](../support/validate_setup.py) | Captures real SDK parameters. A full run makes inference requests, which hosted providers can bill. |
| Offline repository validator | [validate_lab.py](../support/validate_lab.py) | Checks static contracts, syntax, and navigation. |
| Application dependencies | [requirements.txt](../support/requirements.txt) | Runtime requirements for managed and direct execution. |

By default, the experts connect to local OpenSearch over HTTP on `127.0.0.1:9200` without credentials. For direct execution against Instaclustr, override `OPENSEARCH_HOST`, `OPENSEARCH_PORT`, `OPENSEARCH_USER`, and `OPENSEARCH_PASSWORD` using the cluster connection details. See [Choose your lab environment](../tasks/introduction.md#choose-your-lab-environment). Tavily and Finnhub require their own keys for live news and market-data requests. Exported settings take precedence over the optional dotenv file. Each loader uses the first file it finds in the working directory, component directory or lab root. See the [agent contracts](agent-contracts.md).

On the managed path, the CLI resolves shell variables, saved stack settings/secrets, provider outputs/secrets, then manifest defaults. After provisioning, it supplies `OPENSEARCH_HOST`, `OPENSEARCH_USER`, and `OPENSEARCH_PASSWORD` to managed child processes along with the port and TLS settings. It does not write dotenv or export settings to the parent shell. Follow [INSTA.md](../INSTA.md) for that workflow.

Both paths require the news CSV and converted SEC filings. The [News task](../tasks/news-agent.md) and [Financial task](../tasks/financials-agent.md) specify the input locations, ingestion commands, and corpus checks.

The setup validator checks package versions in the active workshop environment and verifies dependency consistency with `python -m pip check`. It also checks native ML imports and Flask async support. Its `--skip-models` and `--inspect-model-requests` modes return exit code `2` when otherwise successful because model readiness is incomplete. Check your selected OpenSearch environment with the separate probes in Task 1. After ingestion, the expert checks verify the corpus mapping and count. Run a workshop query to assess retrieval and the resulting answer.

[Troubleshooting](../troubleshooting/introduction.md)

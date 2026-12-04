[1. Introduction to the Solution and Prerequisites](../tasks/introduction.md)

### Troubleshoot the failed check

For local OpenSearch, run Compose commands from the lab root with `-f scripts/introduction/docker-compose.yaml`. For Instaclustr, check the connection settings and HTTPS probe in [Task 1](../tasks/introduction.md#choose-your-lab-environment). Each application terminal should use the Python environment you prepared in Task 1.

| Symptom | Likely issue and action |
|---|---|
| `No module named pip` | From the lab root, activate the workshop environment with `source .venv/bin/activate`. If `python -m pip --version` still fails there, run `python -m ensurepip --upgrade`, then `python -m pip install -r support/requirements.txt` and `python -m pip check`. |
| OpenSearch logs mention `vm.max_map_count` | The Linux host or VM running the container needs `vm.max_map_count` of at least `262144`. With Podman on macOS or Windows, check the Podman machine. See the [OpenSearch installation guidance](https://docs.opensearch.org/latest/install-and-configure/install-opensearch/docker/). |
| A database container exits with code 137 or repeatedly restarts | Inspect `podman compose -f scripts/introduction/docker-compose.yaml logs opensearch dashboards` and the memory allocated to the container runtime. |
| Port already allocated or container name already in use | Inspect `podman ps -a`. Identify which stack owns `opensearch-single` or the process using ports 9200, 9600 or 5601 before stopping anything. |
| Connection refused on 9200 or 5601 | Check `podman compose -f scripts/introduction/docker-compose.yaml ps`. Wait for both services to report healthy, then retry the laptop probes in Task 1. |
| OpenSearch points to the wrong cluster, reports a TLS error or returns HTTP 401/403 | For local Compose, remove stale connection overrides from your shell and active dotenv file; the default node uses unauthenticated HTTP on loopback. For Instaclustr, verify `OPENSEARCH_HOST`, `OPENSEARCH_PORT`, `OPENSEARCH_USER`, and `OPENSEARCH_PASSWORD`, and keep TLS verification enabled. See [Task 1](../tasks/introduction.md#choose-your-lab-environment) for direct execution or [INSTA.md](../INSTA.md) for managed execution. |
| Index missing or empty on the selected OpenSearch instance | Place the reduced input files in the locations specified by [Task 2](../tasks/news-agent.md) and [Task 3](../tasks/financials-agent.md). Run each expert's ingest step and check its indexed chunk count. |
| Provider HTTP 401/403 | Check that the Python process inherited your chosen inference key and that its account has access to the model reported by the validator. Keep the key private. |
| Provider HTTP 404 | Check the reported provider and model against your account’s available models. For third-party endpoints, see the [compatible-provider guide](../references/OPENAI_COMPATIBLE.md). |
| Provider HTTP 429 | Inspect quota, billing status, or rate limits before retrying. |
| Provider rejects request parameters | From the lab root run `python support/validate_setup.py --inspect-model-requests`. Anthropic uses Messages with `max_tokens`. OpenAI and compatible endpoints use Chat Completions with `max_completion_tokens`. See the [compatible-provider guide](../references/OPENAI_COMPATIBLE.md) for a third-party endpoint. |
| Provider rejects a token budget | Use the request inspection command above to identify the model and the requested output budget. Compare them with the limit in the provider’s error response. |
| Provider TLS or connection error | Check outbound HTTPS, DNS, proxy settings, and trusted certificates. |
| An embedding download or local inference fails | Check connectivity to the model repository, available cache space, native package imports, and memory. Run `python support/validate_setup.py --native --check-embeddings` from the lab root to retry embedding inference and the setup checks. For Qwen or Nemotron startup, see the [on-device model guide](../references/NATIVE_SETUP.md). |

After switching inference providers, restart the affected Python processes from the same virtual environment. Existing shell exports take precedence over values in the optional lab-root `.env`. The model credentials belong to the laptop processes. Keep OpenSearch and Dashboards running through Task 5.

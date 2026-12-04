# 1. Introduction to the Solution and Prerequisites

This workshop builds a technology-company research assistant with three responsibilities: a **News Expert** finds company developments, a **Financial Expert** examines filings and market information, and an **Orchestrator Expert** delegates work and checks whether the answer is complete. A combined question can connect a company's technology activity with its reported financial results.

This is a **Mixture of Experts at the application level**: independently governed agents own different kinds of questions. The Orchestrator's **reinforcement loop** is a bounded sequence of planning, delegation, evaluation, and correction.

In this task, you connect to OpenSearch, set up Python on your laptop, and validate your inference provider. Tasks 2 and 3 use the same Python environment to ingest the news CSV and quarterly filings into your chosen OpenSearch instance.

![Technology-company research agent architecture](../images/introduction/demo-architecture-simplistic-final.png)

The diagram labels the planning role with a local model, Nemotron. In this walkthrough, your hosted provider serves both roles. ORCH handles planning and review, and LLM generates answers. [Solution architecture](../architecture.md)

## What each component does

| Component | Function in the lab | What crosses its boundary |
|---|---|---|
| Python 3.12 on your laptop | Runs ingestion, MCP servers, agents, and the client in the same virtual environment, using a separate terminal for each foreground service. | Source files, locally computed embeddings, API requests, retrieved evidence, and responses. |
| OpenSearch and OpenSearch Dashboards | OpenSearch indexes the chunks and vectors you create in Tasks 2 and 3. Dashboards provides a browser interface to the database. | Document chunks, metadata, vectors, search requests, and results. |
| OpenAI or Anthropic | Runs the planning/review and answer-generation models. | Prompts, selected evidence, and model responses over HTTPS. |

Later, **MCP** connects each specialist to bounded tools and data. **A2A** connects the Orchestrator to those specialists. The Orchestrator manages coordination between the experts and enforces the solution's governance rules.

## Choose your lab environment

Use a host terminal on Linux or macOS. On Windows, use a WSL2 Linux shell for Python, Make, and the commands below. Keep the checkout in that distribution. If running local containers, use a Compose engine whose published loopback ports are reachable from the same shell. [WSL installation](https://learn.microsoft.com/en-us/windows/wsl/install)

**OpenSearch:** The default settings are for a local OpenSearch instance running in Podman or Docker, with HTTP on `127.0.0.1:9200` and no credentials. If you want to use an OpenSearch instance on [Instaclustr](https://www.instaclustr.com/), override `OPENSEARCH_HOST`, `OPENSEARCH_PORT`, `OPENSEARCH_USER`, and `OPENSEARCH_PASSWORD` with your cluster's connection details. Set the host to the hostname without a scheme or port. Export these variables in each terminal that runs the lab, or set them in the optional lab-root `.env` file. Keep certificate verification enabled, and skip the local container setup when using Instaclustr.

This walkthrough uses OpenAI or Anthropic for inference. For Qwen and Nemotron running on your own device, use the [native model setup](../references/NATIVE_SETUP.md). For a third-party endpoint, see [OpenAI-compatible providers](../references/OPENAI_COMPATIBLE.md).

### Before you begin

Install Python 3.12 with `venv` and pip, Git, Make, and curl. For local OpenSearch, install [Podman with a Compose provider](https://podman-desktop.io/docs/compose/setting-up-compose). If you already use Docker with Compose, use `docker compose` for the Compose commands below and skip the Podman machine setup. If using Instaclustr, no local container engine is required. Prepare a key for your inference provider, a Tavily key for live news, and a Finnhub key for market data. You will also need the workshop news CSV and converted quarterly filings. Tasks 2 and 3 give their expected locations.

Check the tools in your host terminal (omit the Podman checks if using Instaclustr, or check the corresponding Docker commands if using Docker):

```bash
podman --version
podman compose version
python --version
git --version
make --version
```

**Expected:** each tool reports its version. A "provider not found" error from `podman compose` means the engine needs a Compose provider.

### Windows and macOS: start the Podman machine

If running local containers with a Podman machine, inspect existing machines:

```bash
podman machine list
```

When no machine exists, initialize one and start it:

```bash
podman machine init --cpus 4 --memory 8192 --disk-size 64
podman machine start
```

If the machine already exists, start it if needed. On a native Linux engine, including Podman running directly in WSL2, use `podman info` to check connectivity.

## Step 1: open the lab directory

Open the checkout on your laptop. Run the commands in this task from the **lab root**, the directory containing `tasks/`, `scripts/`, and `support/`:

```bash
ls scripts/introduction/docker-compose.yaml support/requirements.txt
```

**Expected:** both files are present. For local OpenSearch, Compose uses the first file to run the database services. The second contains the dependencies for the Python programs you will run on your laptop.

## Step 2: choose your inference provider

Export **one inference key** in your host terminal. Both the planning and generation roles use that provider and its default model.

**OpenAI** is the default and uses `gpt-6-luna`.

```bash
export OPENAI_API_KEY='your-openai-key'
```

**Anthropic** uses `claude-haiku-5-5`. The lab selects Anthropic when its key is the only inference key present. If both keys are present, the lab selects OpenAI.

```bash
export ANTHROPIC_API_KEY='your-anthropic-key'
```

The live tools have separate credentials. Tavily supplies current reporting in Task 2. Finnhub supplies financial data in Task 3.

```bash
export TAVILY_API_KEY='your-tavily-key'
export FINNHUB_API_KEY='your-finnhub-key'
```

Replace the placeholders with your own keys. Each Python process inherits the exports from the terminal that starts it. Repeat the relevant exports in any new terminal that does not already have them. Activating the Python environment in Step 4 keeps those exports available.

## Step 3: start OpenSearch and Dashboards

If using Instaclustr, skip the local container commands in this step. Verify that your configured cluster is reachable over HTTPS before continuing to Step 4. For example, with the connection variables exported in your terminal, the following command prompts for your OpenSearch password and checks cluster health:

```bash
curl -fsS --user "$OPENSEARCH_USER" "https://${OPENSEARCH_HOST}:${OPENSEARCH_PORT}/_cluster/health"
```

Confirm that you have permission to create and populate the lab indexes on the selected cluster before ingestion in Tasks 2 and 3.

For local OpenSearch, follow the remaining instructions in this step. OpenSearch requires `vm.max_map_count` of at least `262144` in the Linux kernel running the containers. Check the current value with `podman machine ssh 'sysctl vm.max_map_count'` for a Podman machine or `sysctl vm.max_map_count` for a native Linux engine. If the value is lower, run the matching command below. [OpenSearch Docker installation](https://docs.opensearch.org/latest/install-and-configure/install-opensearch/docker/)

```bash
# Podman machine
podman machine ssh 'sudo sysctl -w vm.max_map_count=262144'
```

```bash
# Native Linux engine
sudo sysctl -w vm.max_map_count=262144
```

From the lab root, start the two services in the [Compose file](../scripts/introduction/docker-compose.yaml):

```bash
podman compose -f scripts/introduction/docker-compose.yaml up -d opensearch dashboards
podman compose -f scripts/introduction/docker-compose.yaml ps
```

**Leave OpenSearch and Dashboards running from this step through the end of Task 5.** The experts ingest their data in Tasks 2 and 3 and use the same indices when the Orchestrator and client call them in Tasks 4 and 5.

The first start pulls both images. Once the services are ready, check the published ports **from your laptop**:

```bash
curl -fsS 'http://127.0.0.1:9200/_cluster/health?wait_for_status=yellow&timeout=60s'
curl -fsS http://127.0.0.1:5601/api/status
```

**Expected:** OpenSearch reports `green` or `yellow` and `timed_out: false`. Dashboards can take longer. Wait for its status endpoint to report available/green, then open <http://127.0.0.1:5601> in a browser. If either service fails to start, inspect its logs:

```bash
podman compose -f scripts/introduction/docker-compose.yaml logs --tail 80 opensearch dashboards
```

### Understand the network

| Destination | Address from your laptop |
|---|---|
| OpenSearch | `http://127.0.0.1:9200` |
| OpenSearch Dashboards | `http://127.0.0.1:5601` |
| Future Orchestrator API | `http://127.0.0.1:10000/v1/chat/completions`, after Task 4 starts it |
| Inference | The HTTPS endpoint for your chosen provider |

The Compose services bind their published ports to loopback. These are the default database addresses; when using Instaclustr, the agents use your configured OpenSearch host and port instead.

## Step 4: prepare the Python workspace

From the lab root, create a Python 3.12 virtual environment, activate it, and install the workshop dependencies into that interpreter:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r support/requirements.txt
python -m pip check
```

Confirm the active interpreter:

```bash
python --version
python -c 'import sys; print(sys.executable)'
```

**Expected:** Python reports `3.12.x`, its path is inside the lab's `.venv`, and the dependency check passes. In each new host terminal, start at the lab root, run `source .venv/bin/activate`, then change to the component directory named in the task. Leave a service's foreground terminal open while another component uses it.

## Step 5: validate the environment

Run the setup validator from the lab root with the virtual environment active:

```bash
python support/validate_setup.py
```

**Expected:** exit `0` and `READY FOR TASK 2`. The validator checks Python, dependencies, the agents' configuration, and governance settings. It captures the agents' request parameters and submits a short readiness prompt for each distinct model profile. Hosted probes can incur API charges. By default, each probe uses at most 512 output tokens and disables automatic network retries. Use the connection checks in Step 3 to verify your selected OpenSearch environment.

An illustrative successful run ends with:

```text
[PASS] Model: ...
[WARN] Full output ceilings: ...
[SKIP] Embedding model download: Optional. ...
[SKIP] Later-task services: ...

READY FOR TASK 2
```

The full-ceiling warning means the probe tested a smaller output budget than the agents may use during the workshop.

| Exit code | Meaning | Next action |
|---|---|---|
| `0` | Required Task 1 checks passed. | Review any warnings and continue. |
| `1` | A required check failed. | Resolve the reported failure and rerun. |
| `2` | The validator skipped the model calls. | Run the full validation before continuing. |

To check the Python environment and agent configuration without making model API calls:

```bash
python support/validate_setup.py --skip-models
```

To also cache the embedding weights and verify the News Expert can produce a finite, normalized vector:

```bash
python support/validate_setup.py --check-embeddings
```

The first embedding check downloads the model and can take several minutes. Ingestion takes place in Tasks 2 and 3. [Setup troubleshooting](../troubleshooting/introduction.md)

## Pause or stop the lab

Keep the selected OpenSearch instance available as you continue to Task 2. **After completing Task 5**, stop the foreground Python services with Ctrl+C in their own terminals. If you are using local containers, run this command from the lab root to stop them and retain the indices:

```bash
podman compose -f scripts/introduction/docker-compose.yaml stop opensearch dashboards
```

For a later local workshop session, restart the same containers:

```bash
podman compose -f scripts/introduction/docker-compose.yaml start opensearch dashboards
```

Compose `down` removes the containers. The supplied file has no named data volume, so plan to ingest both datasets again if you remove and recreate the containers.

## What you learned and what comes next

Your Python environment runs on your laptop, the selected OpenSearch instance is reachable, and your provider serves both model roles. Next, ingest the reduced news corpus in [Task 2: News Expert](news-agent.md), then the quarterly filings in [Task 3: Financial Expert](financials-agent.md). Each task verifies the indexed evidence before querying its expert.

Return to the [workshop task index](../README.md#tasks).

# Run Agentic RAG with insta

[insta.yaml](insta.yaml) is the executable contract for the Go CLI.
It runs the workshop's Python modules from this working tree, in Python 3.12.
The five [task pages](README.md#tasks) form the learning sequence.
[AGENTS.md](AGENTS.md) routes coding tools to those same pages and sources.

## Select the lab source

Run managed commands in an `insta` project. Its `.insta/` directory holds
stack and ownership state. The CLI reads the lab's executable manifest,
deployment request, and managed Python requirements. A plain checkout can
use the [direct laptop workflow](#direct-editor-or-laptop-session).

`insta new` obtains `agentic-rag` from the configured catalog
(`davidvonthenen/labs-mirror`, branch `main`). [CLI catalog](https://github.com/davidvonthenen/insta-cli/blob/fe70410423d9b857d244738779eb70be32d3b437/internal/bootstrap/catalog.go)

## Prepare the managed workspace

Install Python 3.12 with `venv`, Git, Make, and the `insta` binary. The
CLI uses POSIX process supervision. Run it on macOS, Linux, or Linux in WSL.
`insta new` installs [support/requirements.txt](support/requirements.txt) into
its managed virtual environment. That includes local query-embedding libraries;
external inference does not eliminate the embedding-model download on first use.

Load `INSTACLUSTR_PROVISION_USERNAME` and `INSTACLUSTR_PROVISION_API_KEY` into
the invoking shell through your credential manager before configuration and
deployment. These are Instaclustr management credentials, kept shell-only by
the CLI; they are different from the generated OpenSearch application login.
Keep them available for platform operations, including eventual teardown.
Leave the application `OPENSEARCH_HOST`, `OPENSEARCH_USER`, and
`OPENSEARCH_PASSWORD` unset for provisioning; the CLI supplies them after creation.

```bash
insta lab list
insta new my-agentic-rag --lab agentic-rag
cd my-agentic-rag
insta config set TAVILY_API_KEY
insta config set FINNHUB_API_KEY
```

Supply one inference key for the stack. Run `insta config set OPENAI_API_KEY`
for OpenAI or `insta config set ANTHROPIC_API_KEY` for Anthropic. The CLI
prompts for each secret without echoing it. With the default settings, the
agents select Anthropic when only its key is present and OpenAI when both
keys are present.

**Expected:** a project with five tasks, a Python 3.12 environment, and the
provider and tool credentials for its managed services.

The manifest declares the `instaclustr-opensearch` provider. The
[CLI OpenSearch provider](https://github.com/davidvonthenen/insta-cli/blob/fe70410423d9b857d244738779eb70be32d3b437/internal/platform/opensearch.go)
reads [deploy-opensearch.json](deploy-opensearch.json) to provision the cluster.
Review that request's cloud, region, and node configuration before deployment.
`insta up` creates the Instaclustr cluster, waits for readiness, records its
connection, and starts the two MCP servers, the two specialists, and the
Orchestrator on your laptop. The CLI gives the cluster a project/stack-specific name. This creates a billable cloud resource.

**A newly provisioned cluster is empty.** After deployment, populate the two
expert indexes with the ingestion operations below.

| Expert | Workshop index |
| --- | --- |
| News | `agenticrag-technews-vector-chunks` |
| Financial | `agenticrag-finfile-vector-chunks` |

Both ingesters and query encoders use `sentence-transformers/all-MiniLM-L6-v2`
(384 dimensions). Ingestion uses 512-character chunks and a 128-character
overlap.

`OPENSEARCH_PASSWORD` is the password environment variable for both managed
and direct execution. The CLI stores the provider's
credentials and supplies `OPENSEARCH_HOST`, `OPENSEARCH_USER`, and
`OPENSEARCH_PASSWORD`, together with `OPENSEARCH_PORT`, to
managed service, task, and coding-session processes.
Both connection credentials select HTTPS in the Python
expert clients. Their certificate and hostname verification are controlled by
`OPENSEARCH_DISABLE_SSL_CERTS` (default `false`). Setting it to `true` skips
both checks in the Python clients only; the CLI still requires a trusted HTTPS
endpoint. Use the override only in an isolated development environment.

For on-device Qwen and Nemotron Orchestrator, follow [local-model setup](references/NATIVE_SETUP.md).
For another inference endpoint, use the [OpenAI-compatible provider settings](references/OPENAI_COMPATIBLE.md).
Apply the selected guide's agent settings with `insta config set` in a managed stack.

The CLI does not read `.env`. Its precedence is shell settings, saved stack
settings/secrets, provider outputs/secrets, then manifest defaults. Managed commands
pass the saved provider connection to their child processes. The parent shell
and project `.env` are separate from this configuration. Direct Python
sessions use dotenv as described below.

## Start, ingest, and validate in workshop order

Supply the corpus inputs before invoking ingestion; they are **not included
in the lab**:

- News: `scripts/news-agent/ai_media_dataset_20250911-1000lines.csv`, with the
  `title` and `content` columns expected by the ingester.
- Financial: converted `.md` filings beneath
  `scripts/financials-agent/quarterly_filings/`, with the issuer metadata and
  optional sidecars described in its ingestion source and task reference.

Use data authorized for this project and keep the selected embedding model
consistent for ingestion and querying. If those inputs are unavailable, stop
before corpus validation and research queries; cluster readiness does not
provide the missing documents. No data download or ingestion runs implicitly.

```bash
insta up
insta task run introduction validate
insta task run introduction model-check
insta task run news-agent ingest
insta task run financials-agent ingest
insta task run news-agent validate
insta task run news-agent query
insta task run financials-agent validate
insta task run financials-agent query
insta task run orchestrator-agent validate
insta task run client validate
insta task run client query
```

**Expected:** `insta up` ensures OpenSearch and starts the five application
services. Each ingest should report a positive chunk count for its dataset.
The expert's `validate` operation then checks its running services, document
count, text and vector mapping (384 dimensions for MiniLM), and the keyword
symbol field for Financial. Inspect the result before issuing a research
query. `client query` opens the interactive client in a terminal.

`model-check` runs the setup validator, which can send
paid model requests. The two specialist `query` operations use the same sample
questions as their Makefiles; they can call model and data providers. The
interactive client's questions can exercise both experts. Follow task
checkpoints to inspect evidence, citations, release outcomes and audits.

The `validate` operations perform only the scope reported in their JSON:
configuration checks, local protocol discovery, and read-only corpus checks.
They do not generate answers or call Tavily/Finnhub tools. The CLI's service
probe checks HTTP status; the Python verifier checks the corresponding response
shape as well. The specialist, Orchestrator and client tasks require the platform, so the CLI
checks its readiness before those task commands. The introduction helper
reports configuration/dependency checks. Neither layer is proof of
factual answer quality.

When configured, the CLI can make a separate model call to narrate a task.
When narration is unavailable, the CLI reports the task metadata and result.

To inspect the services after `insta up`, run `insta task status <task-id>`.
Ingestion and queries remain explicit task operations. After the session:

```bash
insta down
```

**Expected:** owned services stop in reverse dependency order, then the CLI
deletes the OpenSearch cluster it provisioned, including its indexed data.
Local source, configuration, input files, and audit files remain. The CLI
preserves attached clusters. Do not treat `insta down` as a process-only pause.
`insta task stop <task-id>` stops only services exclusively owned
by that task; shared or stack-owned services remain. `insta down` can be called
while services are running; the CLI attempts to stop all owned services before
deleting the cluster. If a stop fails, the CLI returns before calling the
provider deletion API. Preserve the ownership journal, resolve the failed
stop, and retry `insta down`. [CLI shutdown](https://github.com/davidvonthenen/insta-cli/blob/main/internal/cli/lifecycle.go)
Keep task ports available; the CLI will not adopt or stop unrelated processes
occupying them.

### Optional: attach an existing cluster

For an authorized existing HTTPS instance, choose attach mode in a fresh
project or a stack without a recorded owned cluster, then supply its connection:

```bash
insta config set opensearch.mode attach
insta config set OPENSEARCH_HOST
insta config set OPENSEARCH_USER
insta config set OPENSEARCH_PASSWORD
```

**Expected:** the next `insta up` records and uses that connection without
creating a cluster. The managed connection uses verified HTTPS on port 9200
by default. The two workshop indexes must be writable for ingestion. To inspect an existing
read-only corpus, select its index and original encoder and use the expert's
`validate` operation. `insta down` stops managed
services and preserves the attached cluster. Do not switch a recorded owned
cluster to attach mode to bypass its teardown contract.

## Use a coding assistant

```bash
insta exec
```

**Expected:** the CLI's coding workflow can read this lab's instructions and
selected task blueprint and receives the resolved application connection in
its child environment. `insta exec -i` opens its native Codex terminal;
`insta exec --task news-agent` supplies the News task context. The CLI implements the Codex
backend. Claude Code and other editors can use the checkout directly.

Ask the assistant to read `AGENTS.md` and select either the workshop flow or
the [adaptation workflow](USING_THE_TEMPLATE.md). No repository Skill activation
is required. Prefer declared `insta task` operations in a managed project.
For a custom specialist question, use the existing `python -m src.query
--question ...` from that specialist's directory in the configured environment;
the task runner does not forward arbitrary question arguments. Supply user text
as an argv value, not by constructing a shell or Make expression.

## Direct editor or laptop session

Open the lab checkout in Codex, Claude Code, or another editor. Point the
assistant at `AGENTS.md`; `CLAUDE.md` delegates to the same instructions.
Follow [Task 1](tasks/introduction.md) to select local OpenSearch (the default)
or connect directly to an Instaclustr cluster using its connection settings,
supply your inference provider's API key, prepare Python 3.12, and check model
access. Keep local database containers running through Task 5 if used. The agents, MCP servers, and client run in your laptop terminals. Activate the workshop environment in each terminal. A
separately opened editor or shell does not inherit a managed stack's provider
outputs. Use `insta exec` when you want the managed connection.

With the two source datasets in place, run both ingesters from their own
component directories and check both indexes. From the lab root:

```bash
(cd scripts/news-agent && make ingest)
(cd scripts/financials-agent && make ingest)
python support/verify_runtime.py news-agent --corpus-only
python support/verify_runtime.py financials-agent --corpus-only
```

**Expected:** both indexes have positive counts and a 384-dimensional vector mapping for 
the default encoder (positive dimensions only for custom encoders).
Run the existing foreground commands in separate
terminals, each starting at the lab root with the same virtual environment selected:

| Service | Command |
| --- | --- |
| Tavily MCP | `cd scripts/news-agent && make mcp` |
| News Expert | `cd scripts/news-agent && make agent` |
| Finnhub MCP | `cd scripts/financials-agent && make mcp` |
| Financial Expert | `cd scripts/financials-agent && make agent` |
| Orchestrator | `cd scripts/orchestrator-agent && make agent` |
| Interactive client | `cd scripts/client && make client` |

The three configuration loaders prefer exported variables, then a
component-local `.env`, then the lab-root `.env`.
Avoid shared `APP_URL`, `OPENSEARCH_INDEX`, or `AUDIT_LOG_PATH` overrides that
would collapse distinct component endpoints, corpora or logs.

## Custom corpora and checks

The manifest exposes each expert's existing `ingest` operation for deliberate
use with project source data. The lab contains neither the news CSV nor filing
Markdown. Follow [the adaptation guide](USING_THE_TEMPLATE.md) and each
ingestion source before invoking it. New provisioned clusters require ingestion
before corpus checks and research queries. Re-ingestion replaces chunks with
matching news dataset IDs or filing paths.

Offline checks, from the lab root:

```bash
python -m pip install -r support/requirements-test.txt
python support/validate_lab.py
```

**Expected:** the checker reports on the schemas, source, and navigation. Use the `model-check` operation above to verify your actual credentials, selected models, and endpoints.

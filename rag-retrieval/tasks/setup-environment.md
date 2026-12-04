# Task 1: Prepare the workspace

Every task in this lab runs against the same Instaclustr OpenSearch cluster and the same LLM provider, from one Python environment and shared configuration. This manual workshop path uses a lab-root `.env`; `insta` and coding tools can supply the same settings through the process environment. In this task you prepare that shared workspace once, then run a setup check before you start Baseline Vector RAG.

Why these services and models were chosen is explained in [Infrastructure choices](../concepts/INFRASTRUCTURE_CHOICES.md) and [Embedding models](../concepts/EMBEDDING_MODELS.md#why-this-lab-uses-minilm).

## What you will learn

You will clone the lab, create its Python environment, install the shared dependencies, configure the services every task uses, and run a setup check that reports problems by name without printing a secret.

The practical sequence is:

| Step | Activity | Checkpoint |
| --- | --- | --- |
| [1](#step-1-enter-the-existing-workspace) | Clone the lab and open its root. | `README.md`, `architecture.md`, `scripts/`, and `support/` are present. |
| [2](#step-2-set-up-the-environment) | Create `.venv` and install dependencies. | `pip` and the spaCy model download finish without errors. |
| [3](#step-3-configure) | Create `.env` from `support/.env.example` and fill it in. | `.env` exists at the lab root with real values. |
| [4](#step-4-verify-the-workspace) | Run `support/validate_setup.py`. | It prints `Setup check passed.` |
| [5](#step-5-pick-a-task) | Choose where to start. | You know which task page to open next. |

## Understand the workspace

The [environment reference](../references/setup-environment.md) records the exact settings, files, and writes involved. How the code is organized, and what is shared between tasks versus specific to one, is described in [`architecture.md`](../architecture.md#repository-layout). The sections below explain what you need and why.

### Accounts you'll need

- An [Instaclustr](https://www.instaclustr.com/) OpenSearch cluster, set up as in [Your OpenSearch cluster](#your-opensearch-cluster). Every task shares one cluster; each task just uses different index names.
- An LLM provider. Pick one:
  - **OpenAI or an OpenAI-compatible endpoint (default):** an API key and a model your account can call. Use `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, and `OPENAI_MODEL`; set `OPENAI_BASE_URL` for another compatible endpoint.
  - **Anthropic API:** an Anthropic API key and an available Claude model. Use `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY`, and `ANTHROPIC_MODEL`. This path uses `anthropic.Anthropic` and requires no AWS account.
  - **Amazon Bedrock:** AWS credentials and access to the selected Anthropic Claude model or inference profile in your configured region. Use `LLM_PROVIDER=bedrock`, `BEDROCK_MODEL_ID`, and `AWS_REGION`. This path uses `anthropic.AnthropicBedrock` with AWS authentication; it does not require `ANTHROPIC_API_KEY`.
- (Optional) A [HuggingFace](https://huggingface.co/) token. The first run downloads the embedding model from HuggingFace; setting `HF_TOKEN` in `.env` gives higher download rate limits and removes the "unauthenticated requests" warning. It does not affect `404 Not Found` lines in the log (see [the troubleshooting entry](../troubleshooting/setup-environment.md#404-not-found-lines-from-huggingfaceco-in-the-log)). Nothing requires it, and the recipe sample is already included, so no dataset download is needed.

The cluster and the LLM provider are paid services, so check each provider's pricing or trial terms first. The query steps in Tasks 2 to 6 make LLM calls that your provider bills.

### Your OpenSearch cluster

Your cluster needs the following:

- **OpenSearch 3.6.0.** This is the version the lab was tested on. Other versions were not tested. Hybrid search (Hybrid RAG (Native)) needs OpenSearch 2.10 or later, the release that introduced the `hybrid` query; that is from the OpenSearch documentation and was not tested here.
- **The AI Search plugin.** Enable it when you create the cluster. It turns on the k-NN plugin automatically, and these two are the only plugins the vector and hybrid tasks need. `validate_setup.py --check-opensearch` (Step 4) reports the AI Search plugin as `neural-search`.
- **The Index Management plugin.** It is normally enabled when a cluster is created. If it isn't on your cluster, enable it. Operationalize Production uses it for audit-log retention, and the same check reports whether it is present.
- **An admin account.** Use the default admin user from the console's **Connection Info** page (Step 3 shows where). The lab creates indexes, writes documents and searches. It deletes only its own indexes (with `--recreate`, or an index with the older layout at ingest), and Hybrid RAG (Native) creates the cluster-level `hybrid-search-pipeline`. A read-only or search-only account fails at ingest. The lab never changes cluster settings or snapshots, which Instaclustr asks you not to give to any user. The role definitions in [`opensearch_roles.json`](../scripts/operationalize-production/src/hardening/opensearch_roles.json) are illustrative and were not tested against the lab. Its `recipe_writer` role lacks delete, refresh and search-pipeline permissions, so do not use it to run the lab as it is.
- **No other settings.** The lab sets `index.knn` on each index itself, so no cluster-wide setting is needed. The data is small (1,823 chunks), and the lab sets no sizing requirement; other cluster sizes were not tested.

### Which models

- **Embedding model: keep the default,** `sentence-transformers/all-MiniLM-L6-v2`. It is small (384 dimensions, about 90 MB), runs on a CPU, needs no account, and downloads on first use. Every index in the lab is built with it, so if you change `EMBEDDING_MODEL` you must re-ingest every task ([Switching the embedding model safely](../concepts/EMBEDDING_MODELS.md#switching-the-embedding-model-safely)).
- **LLM: choose a model appropriate for short grounded answers.** Use the exact model ID available to your account, or the required inference profile ID for Bedrock. Task 6 asks the model to cite its sources as `[R1]`-style tags, so evaluate that behavior with your selection. Provider SDK compatibility and live model access are different checks; [the validation report](../VALIDATION_REPORT.md) records which checks were performed for this revision.

## Before you begin

You need a Bash or zsh terminal, Git, and Python 3.10 or newer with `venv` (Python 3.12 is the default recommended version). The selected provider account must authorize the chosen model; for Bedrock, also check its region and AWS permissions. Your cluster needs the plugins and the admin account described in [Your OpenSearch cluster](#your-opensearch-cluster), and you can keep the default embedding model ([Which models](#which-models)).

Installing dependencies downloads packages from PyPI and the spaCy model. Running any task later also downloads the embedding model into `.cache/` on first use. Keep `.env` private: it holds your cluster password and LLM credentials, and it is git-ignored for that reason.

## Step 1: enter the existing workspace

Clone the [instaclustr/labs](https://github.com/instaclustr/labs) repository and open a terminal in this lab's root directory, the one containing `README.md`:

```bash
git clone https://github.com/instaclustr/labs.git
cd labs/rag-retrieval
ls README.md architecture.md scripts support
```

**Expected:** the listing shows `README.md`, `architecture.md`, and the contents of `scripts/` (six task directories) and `support/`. A missing entry means you're in the wrong directory or have an incomplete copy.

## Step 2: set up the environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r support/requirements.txt
python -m spacy download en_core_web_sm   # needed by Baseline BM25 RAG's ner_service.py, which Hybrid RAG (NER + Rerank) through Operationalize Production reuse
```

Use `python3.12` above for the default environment, or the executable for another installed Python 3.10+ version. Dependency availability still depends on that interpreter and platform.

**Expected:** each command finishes without an error, and your prompt shows the activated `.venv`. The shared requirements install spaCy 3.8.16 and the official OpenAI and Anthropic Python SDKs. The spaCy download selects a compatible `en_core_web_sm` model. Leave this shell active; every later task reuses it. If the spaCy download fails, see [setup troubleshooting](../troubleshooting/setup-environment.md).

## Step 3: configure

**Where to find your connection settings.** In the Instaclustr console, open your cluster, then **Connection Info**, then **OpenSearch REST API**, and select the **Connecting via Load Balancer** tab. That is the connection the lab was tested with, and it needs no sniffing configuration in the client.

| The console shows | Put in `.env` |
| --- | --- |
| The load balancer URL, `https://load-balancer.<id>.cnodes.io:9200` | `OPENSEARCH_HOST=load-balancer.<id>.cnodes.io` (the host only: no `https://` and no port) |
| Port 9200 | `OPENSEARCH_PORT=9200` |
| **Default Credentials for Password Authentication**: the username and password | `OPENSEARCH_USER` and `OPENSEARCH_PASSWORD` |
| The certificate (signed by Let's Encrypt, trusted by default) | `OPENSEARCH_DISABLE_SSL_CERTS=false` (the default) keeps certificate verification enabled for the authenticated HTTPS connection. |

Before the lab can connect, add your machine's public IP address to the cluster's firewall rules; the same page says so. The console removes the default password from its records five days after the cluster is provisioned, so save it, or change it and use the new one. Instaclustr recommends changing it anyway.

```bash
cp support/.env.example .env
# then edit .env: OPENSEARCH_HOST/USER/PASSWORD, and one provider --
#   OpenAI (default): LLM_PROVIDER=openai, OPENAI_API_KEY, OPENAI_MODEL.
#   Anthropic API: LLM_PROVIDER=anthropic, ANTHROPIC_API_KEY, ANTHROPIC_MODEL.
#   Bedrock: LLM_PROVIDER=bedrock, BEDROCK_MODEL_ID, AWS_REGION, and AWS
#   credentials (environment, AWS_PROFILE, or the configured AWS credential source).
```

**Expected:** `.env` exists at the lab root, next to `README.md`. Every task finds it there through [`load_settings()`](../support/common/config.py), whichever `scripts/<task-id>/` directory you run from.

If the required values are already supplied through your shell or an `insta` session, keep that configuration. A `.env` file is optional, and inherited values take precedence over values in a file. See [the managed workflow](../INSTA.md) for the CLI path.

The Python client's protocol follows the credentials: both `OPENSEARCH_USER`
and `OPENSEARCH_PASSWORD` select authenticated HTTPS; leaving both unset or
empty selects HTTP without authentication for an existing endpoint such as
`127.0.0.1:9200`. A partial pair fails the setup/task configuration check.
`OPENSEARCH_DISABLE_SSL_CERTS=true` disables certificate and hostname checks
on authenticated HTTPS; it does not switch the protocol or change other
services' TLS settings. Keep the default `false` for verified HTTPS. This
setting does not start or provision a local OpenSearch service.

**If someone else uses the same cluster,** index names are global to the cluster, so two people running the lab would overwrite each other's data. (Ingest also deletes and re-creates an existing index of the same name when it has the older one-document-per-recipe layout, so use a suffix rather than sharing names with someone else's data. A query never deletes an index.) Give your indexes a suffix by adding these lines to `.env` (replace `yourname`):

```bash
OPENSEARCH_VECTOR_RECIPES_BASELINE_INDEX=recipes-vector-baseline-yourname
OPENSEARCH_BM25_RECIPES_BASELINE_INDEX=recipes-bm25-baseline-yourname
OPENSEARCH_HYBRID_INDEX=recipes-hybrid-yourname
OPENSEARCH_RECIPE_BM25_INDEX=recipes-bm25-yourname
OPENSEARCH_RECIPE_VECTOR_INDEX=recipes-vector-yourname
OPENSEARCH_AUDIT_INDEX=recipes-audit-log-yourname
```

**Expected:** Step 4 lists these names in its `index-names` line. Later task pages show the default index names in their `Expected:` lines (for example `'recipes-bm25-baseline'`); with a suffix, expect your suffixed names instead. Two objects are not covered by the suffix, because they are created once per cluster and shared by everyone: the hybrid search pipeline `hybrid-search-pipeline` (Hybrid RAG (Native)) and the audit-log retention policy `recipes-audit-log-retention` (Operationalize Production). The pipeline is rewritten every time Hybrid RAG (Native)'s `ingest.py` or `query.py` runs (`ingest.py` with the weights you pass, `query.py` always with the defaults, 0.5 BM25 and 0.5 vector), so running that task changes it for everyone on the cluster. The policy is created only if it doesn't already exist and is then attached to your audit index, so if it already exists you share the retention window of whoever created it.

## Step 4: verify the workspace

[`support/validate_setup.py`](../support/validate_setup.py) checks the workspace without connecting to anything. It checks the Python version, the folder layout, the installed packages, the spaCy model, the optional `.env` file, and the required settings (using the same [`require_configured()`](../support/common/config.py) check every task runs). It reports missing settings by name, never their values.

**Mini-task; activated `.venv`, from the lab root:**

```bash
python support/validate_setup.py
```

**Expected:** a `[PASS]` line for each of `python`, `layout`, `dependencies`, `spacy-model`, `env-file`, `configuration`, and `index-names`, followed by `Setup check passed.` and exit code 0. Bedrock also checks `aws-credentials`; OpenAI and the Anthropic API do not need AWS credentials. Illustrative OpenAI-path output follows; the Python version, package count, and index names depend on your environment:

```text
[PASS] python: Python 3.12 (recommended version)
[PASS] layout: README, architecture, support and 6 task folders present
[PASS] dependencies: 13 required packages importable
[PASS] spacy-model: spaCy 3.8.16; model en_core_web_sm loaded
[PASS] env-file: .env found at the lab root
[PASS] configuration: required OpenSearch and LLM settings are present
[PASS] index-names: index names in use: OPENSEARCH_VECTOR_RECIPES_BASELINE_INDEX=recipes-vector-baseline, ...
Setup check passed.
```

If a line says `[FAIL]`, it names what is missing (for example `OPENSEARCH_HOST is not set to a real Instaclustr host`). Fix it in `.env` or the environment and rerun. `[SKIP]` lines mean an earlier failure blocked that check, and a `[WARN]` line does not fail the run. The version check accepts Python 3.10+ without warning merely because it is newer than 3.12. The `aws-credentials` check only looks for credentials; it doesn't call AWS, so it can't tell whether Bedrock model access is granted.

The offline check confirms that values are present, not that the cluster or model accepts them. To also confirm that the cluster answers and the embedding model loads, add the two optional flags (a third, `--check-ner`, confirms the local NER service answers once you've started it in Baseline BM25 RAG):

```bash
python support/validate_setup.py --check-opensearch --check-embeddings
```

**Expected:** two more `[PASS]` lines, `opensearch: cluster reachable, OpenSearch <version>; neural-search plugin: yes; index-management (ISM) plugin: yes` and `embeddings: sentence-transformers/all-MiniLM-L6-v2 loaded, 384 dimensions`. The first run downloads the embedding model, so it takes longer. `opensearch` is read-only: it asks the cluster for its version and plugin list and changes nothing. If it prints `[WARN]` with `neural-search plugin: NO` (the AI Search plugin in the Instaclustr console), Hybrid RAG (Native) will not work on that cluster. A missing ISM plugin only means Operationalize Production reports `[SKIP]` for retention. If the check fails, check the host, port, credentials, and your cluster's IP allow-list.

## Step 5: pick a task

Pick a task and follow its task page, starting with [Baseline Vector RAG](baseline-vector-rag.md) if you want the full progression, or jump straight to whichever failure mode you're curious about. Every task page has its own numbered steps and a completion checkpoint with sample output.

## Completion checkpoint

The workspace is ready when the selected Python environment has `support/requirements.txt` and `en_core_web_sm` installed, configuration is supplied through the environment or a lab-root `.env`, and `python support/validate_setup.py` prints `Setup check passed.`

The [environment source map](../references/setup-environment.md#source-map) lists the files behind these checks. Resolve failures through [setup troubleshooting](../troubleshooting/setup-environment.md) before advancing. To see what each service you just configured is for, and what runs where, read [Infrastructure choices](../concepts/INFRASTRUCTURE_CHOICES.md).

Continue to [Task 2: Baseline Vector RAG](baseline-vector-rag.md), or return to the [task index](../README.md#tasks).

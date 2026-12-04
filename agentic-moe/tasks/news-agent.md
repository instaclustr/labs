# Task 2: News Expert

A useful research answer needs more than relevant text. It needs the right subject authority, evidence from the right time period, and a record of how that evidence became an answer. A model can have accurate facts and still produce an inappropriate conclusion when those boundaries are missing.

In this task, you run the **News Expert**, an independently governed technology-news agent. It combines a historical news corpus in OpenSearch with real-time information retrieved through [Tavily](https://www.tavily.com/) over the internet; Tavily is a real-time API for AI to query in human language to obtain answers. You will inspect each retrieval path, start the expert, ask questions, and trace an answer through its citations and audit record.

This is one expert in the labs's **application-level Mixture of Experts (MoE)** architecture. Here, an expert is an application with a defined responsibility, bounded tools, evidence requirements, and its own validation workflow. This task runs the News Expert independently.

## What you will learn

By the end, you should be able to explain why historical retrieval and current search serve different purposes, why planning and answer generation are separate model roles, and how application code controls evidence ownership, correction, and release. You will also be able to distinguish a successful network request from an answer that actually passed the application's checks.

The practical sequence is:

| Step | Activity | Checkpoint |
|---|---|---|
| 1 | Open the News Expert directory on your laptop and inspect its configuration. | The existing services and News Agent source are available. |
| 2 | Ingest the reduced news CSV and inspect the index. | The news index is populated; its dates and vector mapping are visible. |
| 3 | Retrieve historical evidence directly. | Query embeddings return identifiable article chunks. |
| 4 | Start and test Tavily through MCP. | The bounded news tool returns source records or a diagnosable error. |
| 5 | Start the News Expert. | Its health endpoint and Agent Card respond. |
| 6 | Ask historical, current, and combined news questions. | Source choices and citations match the available evidence. |

## Understand the News Expert before starting it

The expert owns technology-company news: AI activity, products, research, partnerships, acquisitions, leadership, and strategy. It does not turn a news article into authority to provide stock quotes or investment recommendations.

[![News Expert Architecture](../images/news-agent/news-agent-architecture.png)](../architecture.md#5-news-expert)

A news corpus alone does not establish these boundaries. The **harness**, meaning the application code around the models, selects permitted sources, formats evidence, checks outputs, and decides what happens next. This is the practical difference between a model that can discuss a topic and an expert with an inspectable operating contract.

### Why this is Agentic MoE

A fixed RAG pipeline retrieves passages and places them in a generation prompt. This implementation adds a bounded decision-and-feedback workflow: choose permitted retrieval paths, gather evidence, generate a candidate, check it, and corrects the answer or abandons it. When both paths are selected, historical and current retrieval run concurrently.

The correction loop uses the **same evidence registry**, with verification feedback added to the next generation request. It is not an unlimited search loop. With `NEWS_MAX_RETRIES=1`, the expert makes at most two generation attempts: the initial draft and one correction.

[Implementation: request workflow and correction loop](../scripts/news-agent/src/news_agent/news_agent.py)

### Why use separate planning and generation models?

The News Expert contains two model roles. The `ORCH` configuration names refer to the **internal planning/verification role in this expert** and the `LLM` configuration names refer to the **internal answer generation role**; they do not require you to start another agent.

| Role | Responsibility | What the role does not control |
|---|---|---|
| Planning and verification (`ORCH`) | Propose historical/current retrieval and review a candidate against the supplied evidence. | It cannot add tools or override deterministic authority and citation checks. |
| Answer generation (`LLM`) | Explain the approved evidence in natural language, with registered citations and dates. | It does not create trusted source metadata or choose arbitrary tools. |
| Application code | Validate contracts, enforce implemented rules, assign citations, bound retries, construct Sources, and persist the audit. | It does not become a factual knowledge source merely because a check passed. |

Separating those jobs lets you evaluate the planner independently of the generator. Changing how the generator writes leaves the application's authority rules in the hands of the expert. [Demonstration of the two model roles](https://bit.ly/4iqaYhh)

The standard setup uses the same hosted model for both roles. The inference key you selected in Task 1 determines which provider handles these calls.

[Implementation: model configuration](../scripts/news-agent/src/common/config.py)
[Model calls](../scripts/news-agent/src/news_agent/llm.py)
[Verification behavior](../scripts/news-agent/src/news_agent/news_agent.py)

## Before you begin

Complete [Task 1](introduction.md) and its model validation first. Keep your selected OpenSearch instance available, leaving the local containers running if you started them in Task 1. Obtain the reduced workshop news CSV, supplied separately from the lab code. You also need a [Tavily API key](https://www.tavily.com/) for live news search. Direct historical retrieval uses the local embedding model and OpenSearch.

## Step 1: enter the existing workspace

Open three terminals on your laptop. In each terminal, start at the lab root, activate the Python 3.12 virtual environment from Task 1, and enter the component directory:

```bash
cd scripts/news-agent
pwd
```

Use these terminal names throughout the task:

| Terminal | Purpose |
|---|---|
| **A** | Run the Tavily MCP server in the foreground. |
| **B** | Run the News Expert in the foreground. |
| **C** | Run checks, send questions, and inspect evidence and audits. |

Use the same environment as Task 1 in these terminals, including any Instaclustr connection overrides, so Terminal C reports the settings the services use. The News Expert in B uses your chosen `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` for inference. The Tavily MCP server in A uses its separate `TAVILY_API_KEY` for live data.

### Network addresses for this task

| Component | Address on your laptop | Started by |
|---|---|---|
| OpenSearch | `http://127.0.0.1:9200` (default) or your configured Instaclustr endpoint | Database selected in Task 1. |
| Tavily MCP | `http://127.0.0.1:8765/mcp` | Terminal A in Step 4. |
| News Expert | `http://127.0.0.1:9001` | Terminal B in Step 5. |

Let's inspect the effective configuration as it relates to our News Expert.

**Terminal C:**

```bash
python - <<'PY'
from src.common.config import load_settings

s = load_settings()
for label, value in (
    ("OpenSearch", f"{s.opensearch_host}:{s.opensearch_port}"),
    ("News index", s.opensearch_index),
    ("Embedding model", s.embedding_model),
    ("Planner/verifier model", s.orch_model),
    ("Generator model", s.llm_model),
    ("Tavily MCP", s.tavily_mcp_url),
    ("Tavily key present", bool(s.tavily_api_key)),
    ("Policy checks", s.policy_checks_enabled),
    ("Evidence checks", s.evidence_checks_enabled),
    ("Release checks", s.release_checks_enabled),
    ("Model review enabled", s.require_llm_verifier),
    ("Correction attempts", s.news_max_retries),
    ("Audit path", s.audit_log_path),
    ("Store raw query", s.audit_include_query),
):
    print(f"{label}: {value}")
PY
```

**Expected:** OpenSearch points to `127.0.0.1:9200` by default, or your configured Instaclustr host and port. The default news index is `agenticmoe-technews-vector-chunks`. The models match Task 1's selected profile; all three check categories and model review are enabled; correction attempts are `1`; raw-query auditing is `False`. The default embedding model is `sentence-transformers/all-MiniLM-L6-v2`.

The settings check displays key presence without printing the key.

Use the same embedding model for ingestion and retrieval. Two models can produce vectors of equal dimension that represent different meanings.

## Step 2: ingest and inspect the historical news corpus

Place `ai_media_dataset_20250911-1000lines.csv` in `scripts/news-agent/`. In **Terminal C**, with that directory as the working directory, run:

```bash
make ingest
```

**Expected:** the command reports positive article and chunk counts and the news index from Step 1. The first ingest may download the embedding model. Running ingest again replaces chunks with the same dataset ID, which defaults to the CSV filename.

Historical RAG means retrieving from the corpus available to this application, not asking the generation model to remember an article. Inspect that corpus before asking it questions. These read-only probes use [`load_settings()`](../scripts/news-agent/src/common/config.py) and [`create_client()`](../scripts/news-agent/src/common/opensearch_client.py), so they use the same connection configuration and index as the News Expert.

**Terminal C:**

```bash
python - <<'PY'
import json
from src.common.config import load_settings
from src.common.opensearch_client import create_client

s = load_settings()
client = create_client(s)
try:
    count = client.count(index=s.opensearch_index)["count"]
    print(json.dumps({"index": s.opensearch_index, "count": count}, indent=2))
    if count == 0:
        raise SystemExit("The news index is empty. Check the ingest output before retrieval.")
finally:
    client.close()
PY
```

**Expected:** `count` is greater than zero. It counts indexed **chunks**, not distinct articles. If the index is missing or empty, compare its name with the ingest output and confirm the CSV contains usable article content.

Inspect the vector field:

```bash
python - <<'PY'
import json
from src.common.config import load_settings
from src.common.opensearch_client import create_client

s = load_settings()
client = create_client(s)
try:
    mapping = client.indices.get_mapping(index=s.opensearch_index)
    print(json.dumps({
        name: details["mappings"]["properties"].get("embedding")
        for name, details in mapping.items()
    }, indent=2))
finally:
    client.close()
PY
```

**Expected:** the `embedding` field is a `knn_vector` with a dimension and a method identifying `hnsw`, `lucene`, and `cosinesimil`. Use the returned dimension rather than guessing one.

Next inspect publication coverage and a few source records without printing their embedding arrays:

```bash
python - <<'PY'
import json
from src.common.config import load_settings
from src.common.opensearch_client import create_client

s = load_settings()
client = create_client(s)
try:
    result = client.search(index=s.opensearch_index, body={
        "size": 3,
        "sort": [{"published_at": {"order": "desc", "missing": "_last"}}],
        "_source": ["dataset_id", "title", "published_at", "domain", "url",
                    "source_path", "chunk_index", "text"],
        "aggs": {
            "earliest": {"min": {"field": "published_at", "format": "yyyy-MM-dd"}},
            "latest": {"max": {"field": "published_at", "format": "yyyy-MM-dd"}},
            "undated_chunks": {"missing": {"field": "published_at"}},
        },
    })
    print("Publication coverage:")
    print(json.dumps(result["aggregations"], indent=2))
    for hit in result["hits"]["hits"]:
        record = dict(hit["_source"])
        record["chunk_id"] = hit["_id"]
        record["text"] = record.get("text", "")[:450]
        print(json.dumps(record, indent=2, ensure_ascii=False))
finally:
    client.close()
PY
```

**Expected:** article titles, publisher information, dates, original URLs when available, and a locator back to a CSV record and chunk. Several chunks can share an article title. The displayed text is deliberately shortened for inspection.

The maximum publication date is the latest **dated record present**, not proof of complete coverage through that date. Missing dates, gaps in company coverage, and a snapshot's collection date are separate issues. A date embedded in a CSV filename is not sufficient to establish a hard cutoff. Remember this distinction when interpreting "current" answers.

The probes inspect the local index used by the expert. You can also explore it in OpenSearch Dashboards at `http://127.0.0.1:5601`.

### How news ingestion works

The code behind `make ingest` parses CSV article records, joins their content paragraphs, creates overlapping chunks, embeds a retrieval representation, and bulk-indexes vectors with provenance metadata. Only the `title` and `content` CSV columns are required; date, domain, URL, tags, and record identifiers enrich the result.

```text
CSV article
  -> normalize article text and metadata
  -> split into overlapping character chunks
  -> add title/date/source/tags to the embedding input
  -> create normalized vectors
  -> store each original chunk, vector, and source metadata in OpenSearch
```

The command-line defaults are **512 characters per chunk**, **128 characters of overlap**, and **16 chunks per embedding batch**. A larger chunk can retain more context but mix topics; a smaller one can locate a precise fact but lose the explanation surrounding it. Overlap helps at boundaries while adding duplicate text and embedding/index work. These values are workshop choices, not universal optima.

A batch is a processing group, not a larger evidence chunk. The metadata-enriched embedding input helps associate a passage with its article, while the stored `text` remains the original chunk used as evidence. No text-generation model is used to rewrite those chunks during ingestion.

Read [Chunking Strategies for the News Expert](../concepts/CHUNKING_STRATEGIES.md) for the exact splitter behavior, alternative implementations, and a non-destructive experiment workflow. That guide is optional; no re-ingestion is required to complete this task.

[Implementation: CSV parsing, chunking, identities, and embedding input](../scripts/news-agent/src/ingest.py)

## Step 3: retrieve historical evidence without generating an answer

Before involving a planner or generator, verify historical retrieval on its own. Complete Step 2 first. The retriever calls [`ensure_index()`](../scripts/news-agent/src/common/opensearch_client.py) during initialization. It can create an index or add missing metadata mappings. Ingestion supplies the article chunks.

**Terminal C:**

```bash
python - <<'PY'
from src.common.config import load_settings
from src.news_agent.rag import HistoricalNewsRetriever

s = load_settings()
items = HistoricalNewsRetriever(s).search(
    "Historical background of NVIDIA artificial intelligence products and research"
)
print(f"Retrieved {len(items)} evidence items")
for item in items:
    print(f"\nChunk ID: {item.source_id}")
    print(f"Title: {item.title}")
    print(f"Published: {item.published_at or 'not supplied'}")
    print(f"Record: {item.path}; chunk: {item.chunk_index}; score: {item.score}")
    print(item.text[:450])
PY
```

**Expected:** identifiable historical chunks, up to `RAG_TOP_K`. The retriever loads the same embedding model you used during ingestion to create a vector for the new question. New Python processes can reuse the model files cached on your laptop.

This probe calls the repository's retriever directly. It does not invoke a generation model, Tavily, or the full request audit workflow. It also does not assign `H#` labels; the expert assigns those when it constructs a request's evidence registry.

The examples use NVIDIA as a query, not a guarantee of a matching article in every snapshot. Check the returned text. When another company is better represented, use that company in the remaining exercises. Similarity alone does not establish that a passage answers the question; this retriever has no minimum relevance-score gate.

### How vector retrieval works here

The embedding model turns the question into a normalized numerical vector. OpenSearch compares it with stored chunk vectors using cosine similarity and a Lucene HNSW nearest-neighbor index. HNSW provides an approximate search through the vector space; it is not a factual verifier. Normalization gives the vectors unit length; it does not make the source text trustworthy. [Vector-search reference](https://docs.opensearch.org/latest/query-dsl/specialized/k-nn/index/)

| Setting | Default | Actual role in this implementation |
|---|---|---|
| `RAG_TOP_K` | `5` | Maximum historical items returned to the evidence registry. |
| `RAG_NUM_CANDIDATES` | `5` | Influences the fetched candidate count and the request's `method_parameters.ef_search`. |
| `RAG_MAX_CHUNKS_PER_SOURCE` | `2` | Prefers at most two chunks from an article on the first selection pass; deferred chunks can fill remaining slots. |

**Troubleshooting:** For a dimension error, restore the expected query embedding configuration and inspect the mapping created during ingestion. Do not delete the workshop index. For a download failure, check outbound access, available memory, and cache disk space. A populated index can still return irrelevant evidence if the corpus lacks the requested topic or uses a different embedding space.

[Implementation: embedding wrapper](../scripts/news-agent/src/common/embeddings.py)
[Retrieval and diversity selection](../scripts/news-agent/src/news_agent/rag.py)
[OpenSearch query construction](../scripts/news-agent/src/common/opensearch_client.py)

## Step 4: start and test Tavily through MCP

### Why use Tavily as well as historical RAG?

The stored corpus is a snapshot. It cannot supply a development that was never ingested, including reporting after its collection cutoff. [Tavily](https://www.tavily.com/) provides an external search path for those newer data points instead of asking the model to "halucinate" a fact.

The two sources are complementary: historical articles provide earlier context, and current search can supply newer real-time reporting. An item returned by current search is not automatically newer than every historical item. Dates still matter, and the application does not automatically derive a Tavily date filter from the corpus's maximum publication date.

**MCP**, or [Model Context Protocol](https://github.com/github/github-mcp-server), is the tool boundary in this path. The local server exposes one bounded operation, `search_technology_news(question)`. The expert's adapter calls that named tool; the generator does not receive arbitrary browsing or shell access.

[Implementation: MCP tool](../scripts/news-agent/src/tavily_mcp_server.py)
[Bounded MCP client](../scripts/news-agent/src/news_agent/mcp_news.py)

### Start the MCP server

**Terminal A**, with `TAVILY_API_KEY` available to the Tavily MCP server:

```bash
make mcp
```

**Expected:** the server starts its Streamable HTTP transport at `http://127.0.0.1:8765/mcp`. Startup alone does not validate the key: the Tavily client is initialized lazily when a tool call is made.

### Call the exact adapter used by the expert

**Terminal C:**

```bash
python - <<'PY'
import asyncio
from src.common.config import load_settings
from src.news_agent.mcp_news import TavilyNewsMCPClient

async def main():
    items = await TavilyNewsMCPClient(load_settings()).search(
        "What are NVIDIA's latest artificial intelligence announcements this week?"
    )
    print(f"Usable current-news items: {len(items)}")
    for item in items:
        print(f"\nTitle: {item.title}")
        print(f"URL: {item.url}")
        print(f"Published: {item.published_at or 'not supplied'}")
        print(f"Retrieved: {item.retrieved_at}")
        print(item.text[:450])

asyncio.run(main())
PY
```

**Expected:** source records with titles, HTTP(S) URLs, snippets, retrieval times, and publication dates when supplied. Up to three usable results are expected under the default result limit, but zero results is possible. This is a real Tavily search, not a full News Expert request; it creates no News Expert request audit entry and no `W#` citations yet.

A raw `curl` GET to `/mcp` is not a substitute for this test. MCP has its own transport/session behavior; the supplied adapter exercises the application's actual call path.

### What is bounded in the search request?

The [Tavily client](../scripts/news-agent/src/common/tavily_client.py) sends the incoming question, with these choices fixed by code or configuration:

| Choice | Lab behavior | Reason |
|---|---|---|
| Search category | `topic="news"` | Select news reporting rather than a general-purpose search category. |
| Search depth | `basic` | Bound the retrieval operation for the demonstration. |
| Results | `WEB_SEARCH_MAX_RESULTS=3` | Limit how much external material enters the evidence set. |
| Provider-written answer | `include_answer=False` | Request source material, not another ready-made answer to accept as authority. |
| Full pages and images | `include_raw_content=False`, `include_images=False` | Keep the response focused on snippets and source metadata. |
| Time range | Day for "today"; week for "this week"; year for "this year"; otherwise month by default. | Apply a bounded recency window using the implemented phrase rules. |

The client also removes duplicate URLs and rejects malformed/non-HTTP(S) URLs. These are structural controls, not publisher fact-checking or a source-domain allowlist. A URL being valid does not make an article correct.

Tavily's time-range filter concerns recency of publication or updates, not a guarantee of a publication date on every result. The lab's phrase matching is not a general calendar parser; for example, its handling of "last year" requests a rolling year rather than calculating a previous calendar year. [Search parameter reference](https://docs.tavily.com/documentation/api-reference/endpoint/search)

**Troubleshooting:** For connection refusal, keep Terminal A running and verify `TAVILY_MCP_URL`. For missing-key or authorization errors, supply the key in Terminal A and restart `make mcp`. Check that server's logs for the underlying provider error. For quota/rate-limit errors, resolve the account limit rather than repeatedly retrying. For zero results, try a broader news question; do not fabricate replacement evidence.

## Step 5: start the News Expert

**Terminal B:**

```bash
make agent
```

Leave it running.

**Terminal C:**

```bash
curl --fail --silent --show-error \
  http://127.0.0.1:9001/health | python -m json.tool

curl --fail --silent --show-error \
  http://127.0.0.1:9001/.well-known/agent-card.json | python -m json.tool
```

**Expected:** health reports `status: "ok"`, the configured historical index, MCP URL, and model identifiers. The Agent Card advertises a JSON-RPC interface using protocol version `1.0` and the News Expert's capabilities. The lab pins `a2a-sdk==1.1.2`; that package version is not the advertised protocol version.

Health confirms that this server responds and reports configuration. It does not run live OpenSearch, Tavily, or model probes. That is why the earlier checks and the next end-to-end queries are separate checkpoints.

The direct query client uses A2A to fetch this card, send a text request, and collect the `news_result` artifact. You are testing the expert's network contract, not calling its Python answer function in-process. No additional agent is required.

[Implementation: server and health](../scripts/news-agent/src/news_agent/__main__.py)
[A2A query client](../scripts/news-agent/src/query.py)

## Step 6: ask the News Expert questions

Run the following in **Terminal C**, one request at a time. Wording, latency, retrieved articles, citation numbers, and results vary with the corpus and providers. An example question is not a fixed answer key.

### Historical context

```bash
make client QUESTION="Describe the historical background of NVIDIA's work in artificial intelligence. Use the historical corpus and include publication dates where available."
```

**Observe:** historical retrieval should be selected, and supported historical claims should use `H#` citations. The model planner may additionally select current retrieval; asking for historical context is not a hard "historical only" API flag. Inspect the route in the audit rather than inferring tool use solely from the wording of the prompt.

### Current reporting

```bash
make client QUESTION="What are NVIDIA's latest artificial intelligence announcements this week? Include publication dates where available."
```

**Observe:** current retrieval should be selected. Supported current-reporting claims should refer to `W#` evidence. Do not treat the time of retrieval as the date the underlying event occurred.

### Historical context and newer developments

```bash
make client QUESTION="Compare the historical background of NVIDIA's AI work with its latest announcements this month. Separate historical context from current reporting and cite the supporting sources."
```

**Observe:** the implemented temporal rules require both retrieval paths for this wording. When both return usable, relevant evidence and the answer uses both, you should see both citation namespaces. Selection of a source does not guarantee that it returns evidence or that the generator cites every retrieved item.

An approved answer has a structure similar to this **illustration**, not these literal claims:

```text
Historical context
<Claim supported by a historical passage and its date.> [H1]

Current reporting
<Claim supported by a current-search source.> [W1]

Sources
[H1] Historical article title, date, URL/record locator, chunk information
[W1] Current source title, available date, URL

Audit ID: <request-specific identifier>
```

The application assigns `H1`, `H2`, and so on to historical items and `W1`, `W2`, and so on to current-search items. These IDs belong to **one request**; `H1` in a later answer may identify a different chunk. The application constructs the final Sources section from registered items actually cited in the answer. The generator does not own their URLs or record metadata.

## Completion checkpoint

Leave Tavily MCP and the News Expert running in Terminals A and B. Keep your selected OpenSearch instance available as you move on to the filing dataset.

Keep these lessons with the implementation:

- **authority limits what the expert may do**
- **provenance explains where its evidence came from**
- **validation controls what the application actually checks**, and
- **auditing records the decision path.**

For additional retrieval experiments, continue with [Chunking Strategies for the News Expert](../concepts/CHUNKING_STRATEGIES.md).

Continue to [Task 3: Financials Expert](financials-agent.md), or return to the [workshop task index](../README.md#tasks).

[Troubleshooting reference](../troubleshooting/news-agent.md)

[Source map](../references/news-agent.md)

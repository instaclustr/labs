# Agentic AI Using Mixture of Experts (MoE) Architecture

This hands-on lab demonstrates an Agentic AI solution built with an application-level **Mixture of Experts (MoE) architecture**. A central Orchestrator routes each request to the appropriate domain expert, evaluates whether the returned information is sufficient, and uses a bounded reinforcement loop to continue, correct, synthesize, release, or withhold the response.

The lab's example is a technology-company research agent with a focus on financials. It brings together historical and current technology news, SEC filing evidence, and current market data so participants can examine how company announcements and strategy relate to financial outcomes. The architecture separates deterministic policy, specialist authority, evidence retrieval, natural-language generation, and release governance instead of assigning every responsibility to one model.

The Orchestrator communicates with the News and Financials Experts through [Agent2Agent (A2A)](https://github.com/a2aproject/a2a). Each expert uses retrieval-augmented generation (RAG) using [OpenSearch](https://opensearch.org) for governed historical data and [Model Context Protocol (MCP)](https://github.com/github/github-mcp-server) for real-time external data. Citations and audit records preserve evidence provenance across these boundaries.

[![Architecture of the Orchestrator, News Agent, Financials Agent, OpenSearch, and MCP data services](images/demo-architecture-simplistic-final.png)](architecture.md#runtime-topology)

## Why Mixture of Experts

This lab applies the Mixture of Experts idea at the application level: a routing mechanism selects separately governed expert agents. It does not implement sparse neural-network MoE layers or train a router. Each expert combines domain-specific policy, evidence sources, tools, and model calls behind its own interface.

Experts are domain experts in knowledge, but more importantly, in policy, workflow, and decision-making. The non-AI equivalent is a microservices architecture where each microservice is intentionally bound by a single function and where separation of concerns is the model; the generalized concept is [Vertical APIs](https://medium.com/point-nine-news/vertical-apis-308a44ef328e). In microservices, you wouldn't want a microservice to control behavior, policies, or workflows in both finance and healthcare... so why build AI solutions using a single foundational LLM backed by a single agent? This is the shift in how production AI solutions operate versus running [Agent Skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) behind a black box.

Each agent's Python code enforces its domain rules, workflow, and audit policy. A2A carries requests between agents. MCP gives each specialist access to its own tools.

If you are interested in reading more about this, check out these research papers:

- [Small Language Models are the Future of Agentic AI](https://arxiv.org/pdf/2506.02153)
- [Dive into Claude Code: The Design Space of Today's and Future AI Agent Systems](https://arxiv.org/abs/2604.14228)

## Ways to Experience This Lab

| This Lab | Local Laptop | CLI | Notebook | Videos |
|---|---|---|---|---|
| **Agentic AI** | [Getting Started](#getting-started) | _Coming soon:_<br>Codex<br>Claude<br>Cursor | _Coming soon_ | [Videos](#videos) |

## Tasks

These tasks are cumulative and build on top of one another leading up to the final task of the client exercising our Agentic research agent.

| Task | Description | Hands-on Lab |
| --- | --- | --- |
| **1. Introduction to our Agentic Researcher** | Start OpenSearch and Dashboards with Compose, prepare Python on your laptop, and validate OpenAI or Anthropic inference. | [Start](tasks/introduction.md) |
| **2. News Expert** | Ingest the news CSV and build a governed specialist that combines historical OpenSearch RAG with current reporting from Tavily MCP. | [Start](tasks/news-agent.md) |
| **3. Financial Expert** | Ingest the converted SEC filings and build a governed specialist that combines exact-ticker retrieval with market data from Finnhub MCP. | [Start](tasks/financials-agent.md) |
| **4. Orchestrator Expert** | Route one-company requests to the specialists over A2A, evaluate completion, and synthesize evidence without crossing authority boundaries. | [Start](tasks/orchestrator-agent.md) |
| **5. Ask with our Client** | Use the OpenAI-compatible client to exercise news, financial, combined, clarification, and conversational follow-up flows. | [Start](tasks/client.md) |

## Getting Started

Run the Python agents, MCP services, and client from your laptop in the same Python 3.12 environment. Task 1 starts OpenSearch and Dashboards with the supplied [Compose file](scripts/introduction/docker-compose.yaml). Keep both containers running through Task 5. Supply one inference key, `OPENAI_API_KEY` for OpenAI (the default) or `ANTHROPIC_API_KEY` for Anthropic. Tavily and Finnhub each need their own key for live data.

Supply the reduced news CSV and converted SEC filings separately. Tasks 2 and 3 show where to place each dataset and how to run `make ingest` for each expert before querying it. Keep the services running in separate terminals as you connect the specialists to the Orchestrator and client.

[Start Task 1: Introduction to our Agentic Technology-company Researcher](tasks/introduction.md)

## Learn with Codex, Claude Code, or Cursor

Coming Soon

## Jupyter Notebook

Coming Soon

## Videos

This session was presented at [API World / AI TechWorld 2026 (Sept 2026)](https://apiworld.co/) in a session titled: [Vertical APIs for Agentic AI: Routing the Right Context to the Right Expert](https://bit.ly/4vTjFUi). You can watch the post conference recording by clicking the image below.

[![Vertical APIs for Agentic AI: Routing the Right Context to the Right Expert](images/youtube-thumbnail-click-here.jpeg)](https://bit.ly/4iqaYhh)
*[Click the image to watch this session](https://bit.ly/4iqaYhh)*

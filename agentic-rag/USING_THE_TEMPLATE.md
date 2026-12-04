# Build a project from the Agentic RAG workshop

Use the workshop as a working reference for domain authority, evidence
retrieval, delegation, and bounded release decisions. Keep its five-task
learning journey available while adapting the components your application
needs. [AGENTS.md](AGENTS.md) gives coding tools the repository workflow;
[architecture.md](architecture.md) and the task references identify the code.

## 1. Define the application before changing code

Establish the target use case, source data, permitted tools, expert domains,
deployment environment, and observable acceptance cases. Ask for missing
decisions only when they materially change implementation. Do useful source
inspection first, and retain decisions the user already supplied.

For example, an infrastructure-support application might assign incident
history to one expert and inventory/capacity data to another. Its Orchestrator
would route requests and compose their evidence without taking over either
expert's data access. That is an architectural adaptation, not a rename of the
News and Financial agents.

Work in the user's chosen destination or branch. Preserve local changes and
keep the workshop available as a reference. Do not create a nested
Git repository inside an existing project.

## 2. Establish the baseline

Use [INSTA.md](INSTA.md) for the managed Python path, or follow the human
[introduction](tasks/introduction.md). Select one runtime before starting
services. Both paths run the Python components from the editable checkout.
The laptop workshop uses local OpenSearch and Dashboards by default, keeping their containers running across all five tasks, or connects to an Instaclustr cluster as described in [Task 1](tasks/introduction.md#choose-your-lab-environment).

Install the checker dependencies into the selected environment and run the
offline integration checks from the lab root:

```bash
python -m pip install -r support/requirements.txt
python support/validate_lab.py
```

**Expected:** the static checker reports the schema, source, and navigation
checks it ran. Record its result. Follow
the selected task's runtime checks separately; offline success does not
establish live readiness.

The managed path provisions Instaclustr OpenSearch from
[deploy-opensearch.json](deploy-opensearch.json) through the existing CLI.
`insta up` makes the cluster connection available to managed commands and
starts the MCP services, specialists, and Orchestrator. Supply the news CSV
and converted SEC filings at the paths in [INSTA.md](INSTA.md). Run each
expert's `ingest` and `validate` operations before issuing research queries.
The laptop workshop uses the same two inputs and runs `make ingest` from
each expert directory. Establish the destination, format, ownership, and
embedding model before ingestion.

Record ownership when choosing the deployment: `insta down` deletes the
managed cluster and its data after stopping services; attached clusters are
retained. Do not use that teardown operation as a process-only pause.

## 3. Choose the boundary to adapt

| Required change | Start with | Preserve |
|---|---|---|
| Different historical corpus | The affected expert's `src/ingest.py`, retrieval module, and OpenSearch helpers | Source identity, metadata, embedding compatibility, evidence provenance, and required entity filters. |
| Different live provider in an existing domain | The affected MCP server, provider adapter, and MCP client | Bounded tool arguments, typed results, timestamps, failure outcomes, and approved tool names. |
| Different planning or generation model | The component's configuration loader and model gateway | Request parameter compatibility, structured-plan validation, retry budgets, and citation handling. |
| New expert with its own authority | The closest expert workflow, models, governance, audit, and A2A entry point | Explicit owned/excluded domains, evidence registry, release outcomes, and independently testable boundaries. |
| New route or expert delegation | Orchestrator models, policy manager, routing workflow, connection adapter, and prompts | Deterministic authority, identity handling, call budgets, response normalization, and composition checks. |
| New application interface | Orchestrator HTTP entry point and client | Session semantics, supported request fields, explicit errors, and returned outcome limits. |

Use the source maps in [News](references/news-agent.md),
[Financial](references/financials-agent.md),
[Orchestrator](references/orchestrator-agent.md), and
[Client](references/client.md). Read the affected functions before editing;
similarly named specialist modules have different contracts.

## 4. Specify evidence and authority explicitly

For each expert, write down its owned and excluded questions, required entity
identity, authoritative sources, allowed tools, evidence fields, citation
namespace, and terminal outcomes. Specify what happens when data is missing,
outdated, ambiguous, or contradictory. Decide how audit failure affects release.

Keep model proposals inside deterministic policy. A new tool description does
not grant unrestricted execution. Preserve exact-symbol filtering when adapting
financial retrieval, and use an equivalent enforced tenant/entity boundary
when the new domain needs one.

Adding a third expert is a coordinated contract change. The present
Orchestrator assumes two specialists, named routes, and a maximum of two
logical specialist calls. Update the contracts, policy, registry, request
construction, budgets, composition, and validation together; adding another
URL does not register an expert.

## 5. Implement and verify a vertical slice

Start with one representative question and one expert's evidence path. Use
deterministic substitutes at model, provider, retriever, and audit boundaries
for assertions about policy and failure handling. Then verify the actual
transport and a live query in the configured environment.

Cover at least the successful evidence path, out-of-scope input, ambiguous
identity, missing evidence, malformed provider output, unknown citations,
bounded correction, and audit failure. A combined route also needs a partial
specialist failure case. See [agent evaluation cases](references/agent-evals.md)
for workflow checks and the architecture's acceptance scenarios for application
behavior.

Change source in place when the current structure fits. Reuse existing Make
targets and `insta` operations. Add a new option or helper only when a concrete
operation cannot be expressed through those interfaces.

## 6. Keep the human and agent views aligned

Update the affected task, source reference, troubleshooting page, executable
`insta.yaml`, and `references/lab.json` together. Explain purpose and tradeoffs
in the existing narrative; put precise interfaces in references and executable
behavior in scripts. Agent instructions should route to this material rather
than duplicate it.

Preserve the task's teaching sequence and place an expected observation beside
each changed exercise. Distinguish service availability from successful
retrieval, provider compatibility, and a factually supported answer. Keep
clarification, withholding, and incomplete evidence visible in completion
criteria.

## Suggested coding-tool prompt

```text
Read AGENTS.md and USING_THE_TEMPLATE.md. Use this Agentic RAG workshop
as the source for the application described below.

Application and users: [describe the target]
Expert domains and boundaries: [describe responsibilities]
Data sources and tools: [identify permitted sources]
Runtime and destination: [identify the environment and project]
Acceptance cases: [list success and failure outcomes]

Inspect the relevant task, reference, source, and executable manifest before
editing. Preserve the human workshop and existing paths. Reuse the current
insta CLI and Python interfaces. Keep model proposals inside deterministic
authority and retain evidence provenance, bounded execution, and explicit
failure outcomes. Implement the requested slice, run meaningful checks,
update affected contracts, and report passed, failed, and unexecuted checks.
```

## Completion record

Summarize what changed, why the selected boundary fits the use case, the files
affected, and the verification performed. Record live checks that still need
credentials or data. Include deployment or data-migration decisions only when
the requested scope includes them; code generation alone does not authorize
production rollout or corpus replacement.

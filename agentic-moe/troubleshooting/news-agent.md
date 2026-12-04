[Task 2: News Expert](../tasks/news-agent.md)

## Troubleshooting reference

| Symptom | Check and next action |
|---|---|
| Cannot connect to OpenSearch | Compare the expert’s effective connection settings with your selected endpoint. For local OpenSearch, check container status and probe `http://127.0.0.1:9200`. For Instaclustr, use the HTTPS cluster health probe in [Task 1 setup](../tasks/introduction.md#step-3-start-opensearch-and-dashboards). |
| News index is missing or empty | Check that the reduced CSV has the required `title` and `content` columns and contains nonempty article text. Run `make ingest` from `scripts/news-agent/` and confirm it reports indexed chunks in the expected local index. [Ingestion and corpus inspection](../tasks/news-agent.md#step-2-ingest-and-inspect-the-historical-news-corpus) |
| OpenSearch returns HTTP 401/403 or a TLS error | The default local service uses HTTP without credentials. For local OpenSearch, remove stale hosted-cluster overrides. For Instaclustr, verify `OPENSEARCH_HOST`, `OPENSEARCH_PORT`, `OPENSEARCH_USER`, and `OPENSEARCH_PASSWORD` in the laptop shell or active `.env` and keep certificate verification enabled. |
| Historical results are irrelevant | Inspect corpus coverage and query wording, then confirm embedding-model compatibility. A nearest neighbor is not necessarily useful evidence. |
| Server health passes but a question fails | Health reports server/configuration state; use the separate retrieval probes and Terminal B's error logs. |
| Port 8765 or 9001 is already in use | Check the existing foreground terminals. Reuse or stop the earlier process instead of launching another copy. |
| Tavily key remains "missing" after an export | Put the export in the MCP server's shell and restart that process; sibling shells retain their own environments. |
| Provider rejects credentials, parameters, or token budget | Revisit Task 1's validated provider profile. Avoid unreviewed dependency upgrades or disabling governance checks. |
| A2A card validation fails | Use `http://127.0.0.1:9001`, not an empty URL or the MCP endpoint. Check the advertised JSON-RPC protocol `1.0` interface. |
| An answer is withheld | Read the audit's attempt-level verification issues. A transport success is not proof of an approved application answer. |
| No audit file appears | Direct retrieval probes do not create request audits. After a full expert request, check the configured audit path, permissions, disk space, and server logs. |
| Ingest cannot find the news CSV | Obtain the reduced workshop CSV separately and place it at `scripts/news-agent/ai_media_dataset_20250911-1000lines.csv`. Run the Make target from `scripts/news-agent/`. |

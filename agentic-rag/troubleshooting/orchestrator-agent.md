[Task 4: Orchestrator Expert](../tasks/orchestrator-agent.md)

## Troubleshooting reference

| Symptom | Check and next action |
|---|---|
| A different inference provider receives the request | In the shell that starts the Orchestrator, keep only your chosen hosted key. With the default settings, OpenAI is selected when both keys are present. An Anthropic key on its own selects Anthropic. Check for stale provider selectors in the shell or an existing `.env`, then restart the host. |
| `src.host_agent` cannot be imported | Re-enter `scripts/orchestrator-agent/`, which contains `Makefile` and `src/host_agent`. |
| Printed model settings differ between terminals | Repeat the settings check in the service terminal using your Task 1 environment, then restart the affected service. |
| Agent Card cannot be reached | Confirm the existing expert process is running and the configured base URL is reachable from the laptop. Return to its earlier task for dependency diagnosis. |
| Discovery succeeds but a later task fails | A card describes an interface, not downstream readiness. Inspect the expert status/warnings and its existing process logs. |
| Host cannot reach port `10000` | Check the Orchestrator terminal for startup errors and confirm it is listening on port `10000`. Repeat the [endpoint probe](../tasks/orchestrator-agent.md#step-6-start-the-orchestrator) from the laptop. |
| `/health` or `/v1/models` returns `404` | Those routes do not exist in this Orchestrator. Use the POST input-contract probe in Step 6. |
| Expected validation probe returns `400` | This is success for the deliberately empty user message. Check `error.code` is `missing_user_message`. |
| Planner/completion fallback warning appears | Inspect the relevant model trace and service log for a schema, policy, parameter, authorization, or timeout failure. A deterministic fallback is not proof the model call succeeded. |
| Model provider rejects the token budget or parameters | Inspect the effective model profile and recorded error. Keep the validated profile; do not disable governance to hide provider incompatibility. |
| An initial single-expert route ends with two experts | Inspect the completion decision and actual delegate list. The current additional-call gate enforces budget/non-repetition, not a separate deterministic relevance check. |
| Combined response contains separate sections | Inspect `synthesis.attempts`, `error_type`, citation sets, and `outcome`. Separate-section fallback can preserve results when synthesis fails. |
| A well-cited answer contains an unsupported statement | Citation membership is not semantic verification. Inspect the underlying expert evidence and acknowledge the verifier's limits. |
| Audit verification reports valid but no record exists | Check the configured path and `records` count. Missing files are treated as empty valid chains; the HTTP rejection probe writes no record. |
| Audit verification or append fails | Preserve the file and inspect permissions, disk space, and corruption. Do not alter the active chain or disable release checks as a repair. |
| Audit records missing after a restart | The default audit path is relative to the process working directory. Start the host from `scripts/orchestrator-agent/` in the same checkout, and compare the resolved audit path in Step 1 with the original location. |


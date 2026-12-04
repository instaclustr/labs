# Use an OpenAI-compatible inference provider

Use this profile for a third-party service that implements OpenAI Chat Completions. The hosted OpenAI profile is the lab default. To use OpenAI or native Anthropic Messages, follow [Task 1](../tasks/introduction.md). To serve Qwen and Nemotron on your laptop with the supplied helpers, follow [Native model setup](NATIVE_SETUP.md).

## Configure the two roles

The agents have two independent model roles. ORCH plans and reviews. LLM generates answers. Both use the compatible profile, but they may use different API bases, model IDs, or credentials. If the provider serves both roles at one endpoint, enter that URL for both.

Add the following settings to the optional `.env` at the **lab root**, or export them in each agent terminal. Replace the example URLs, model IDs, and credentials with your provider's values. Use the provider's API base, including its version path where required. The SDK appends `/chat/completions`.

```dotenv
USE_EXTERNAL_AI=true

ORCH_URL=https://provider.example/v1
ORCH_MODEL=your-planning-model-id
ORCH_API_KEY=your-provider-key

LLM_URL=https://provider.example/v1
LLM_MODEL=your-generation-model-id
LLM_API_KEY=your-provider-key
```

Both roles send `max_completion_tokens` and expect a non-streaming completion with text in `choices[0].message.content`. Keep the Tavily and Finnhub keys from Task 1 available for live news and financial data. [Inference client](../scripts/news-agent/src/common/inference_client.py) · [Nebius configuration example](../scripts/introduction/.env.nebius.example)

## Verify the requests

From the lab root, activate the environment created in Task 1 and run:

```bash
source .venv/bin/activate
python support/validate_setup.py
```

The validator reports each role's model and API base and sends short generation requests. Confirm the reported hosts and model IDs match your selections. An authentication error points to the role's provider key. An unknown-model error points to the model ID or API base. If the validator reports OpenAI or Anthropic, check for an enabled hosted selector in the shell or a component-specific `.env`. The agents prefer shell values and check their component directory before the lab root.

After `READY FOR TASK 2`, continue to [Task 2: News Expert](../tasks/news-agent.md). Follow the same dataset ingestion steps and keep OpenSearch and Dashboards running through Task 5.

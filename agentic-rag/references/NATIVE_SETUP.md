# Run Qwen and Nemotron Orchestrator on your laptop

Use the two supplied Python services to run inference on your own device. Qwen generates answers. Nemotron plans the work and reviews results. The experts and the Orchestrator send requests to these services on loopback. The News and Financial experts use Tavily and Finnhub for live data.

| Agent role | Helper | Model ID served by the Make target | Agent API base |
|---|---|---|---|
| LLM · synthesis | [slm_service](../scripts/introduction/slm_service/) | `Qwen/Qwen2.5-7B-Instruct-1M` | `http://127.0.0.1:8001/v1` |
| ORCH · planning and review | [orch_service](../scripts/introduction/orch_service/) | `nvidia/Nemotron-Orchestrator-8B` | `http://127.0.0.1:8002/v1` |

Complete the database startup and Python environment setup in [Task 1](../tasks/introduction.md). Use the local provider settings in this guide in place of Task 1's hosted provider settings. Run these commands in a host shell at the **lab root**.

## 1. Install the model runtimes

Activate the same Python 3.12 environment you use for the agents:

```bash
source .venv/bin/activate
python -c 'import platform; print(platform.system(), platform.machine())'
```

**Apple Silicon.** Use a native ARM64 Python interpreter (`Darwin arm64`). Install the Xcode command-line tools if needed (`xcode-select --install`) and a CMake installation. For example, with Homebrew:

```bash
brew install cmake pkg-config
python -m pip install -r scripts/introduction/requirements.txt
```

The requirements install MLX and MLX-LM on Apple Silicon. They also include `llama-cpp-python`. The helpers select MLX automatically for this platform.

**Linux, including Ubuntu on WSL2.** The helpers load GGUF weights with `llama-cpp-python`. On Ubuntu 24.04, install the build tools and the model-serving requirements:

```bash
sudo apt-get update
sudo apt-get install -y python3.12-dev build-essential cmake ninja-build pkg-config libopenblas-dev
python -m pip install -r scripts/introduction/requirements.txt
```

Both platforms use the same [runtime requirements](../scripts/introduction/requirements.txt).

## 2. Download the two models for your platform

Choose **one** of these commands. Each downloads both model roles in the format your helpers will load. Allow disk space for the weights and enough memory for both models to stay loaded at the same time.

**Apple Silicon (MLX)**

```bash
python scripts/introduction/native_download_models.py --selection mlx
```

**Linux or WSL2 (GGUF)**

```bash
python scripts/introduction/native_download_models.py --selection gguf
```

The downloader checks each artifact and records the resolved Hugging Face revisions in `~/models/model-manifest.json`. The default paths under `~/models/` match the services' configurations:

| Runtime | Qwen weights | Nemotron weights |
|---|---|---|
| MLX | `Qwen2.5-7B-Instruct-1M-4bit/` | `Orchestrator-8B-4bit/` |
| GGUF | `Qwen2.5-7B-Instruct-1M-Q5_K_M.gguf` | `Nemotron-Orchestrator-8B-q4_k_m.gguf` |

[Download script and model sources](../scripts/introduction/native_download_models.py)

## 3. Start the two services

Open two host terminals at the lab root. Start the helpers in their own terminals before selecting local inference for the agents in Step 4. Keep both terminals open while using the models.

**Terminal 1 · Qwen**

```bash
source .venv/bin/activate
make -C scripts/introduction/slm_service slm-service
```

**Terminal 2 · Nemotron Orchestrator**

```bash
source .venv/bin/activate
make -C scripts/introduction/orch_service orch-service
```

Wait for each service to finish loading its weights. In a third terminal:

```bash
curl -fsS http://127.0.0.1:8001/health
curl -fsS http://127.0.0.1:8002/health
```

**Expected:** each response reports `status: ok`, the model ID in the table above, and runtime `mlx` or `gguf`. If a process exits during loading, check the reported path and runtime against Step 2. To check the installed dependencies, both artifacts for the selected runtime, OpenSearch, and both model services together, run this from the lab root with the virtual environment active:

```bash
python scripts/introduction/native_verify_environment.py --services
```

## 4. Point the agents at the local models

In each terminal that runs the validator or an agent, select the local endpoints:

```bash
export USE_EXTERNAL_AI=true
```

The agents use the loopback URLs and model IDs in the table above. The local model services require no inference key. Keep the Tavily and Finnhub keys from Task 1 available in the specialist terminals for live data.

## 5. Verify generation and continue the lab

With both services running, activate the environment in a third terminal at the lab root and exercise both model roles through the agents' actual request profiles:

```bash
source .venv/bin/activate
python support/validate_setup.py
```

**Expected:** the agents report the local model IDs and URLs, the generation probes return text, and the validator exits `0` with `READY FOR TASK 2`. A successful health response alone checks the loaded server, while these probes also exercise generation.

Continue to [Task 2](../tasks/news-agent.md) and [Task 3](../tasks/financials-agent.md) to ingest the news and filings into the same OpenSearch instance used by the hosted-provider walkthrough. Keep OpenSearch, Dashboards, and both model services running through Task 5. After the workshop, press Ctrl+C in each model-service terminal. The downloaded weights remain available for the next session.

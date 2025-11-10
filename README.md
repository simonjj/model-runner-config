# Model Runner Config Service

A FastAPI service that automatically configures [model-runner](https://github.com/docker/model-runner) on startup. It reads model specifications from environment variables, waits for model-runner to become available, then creates and configures each model via the model-runner REST API.

![model-runner-config-log-screenshot](./misc/model-runner-config-log.png)

## What It Does

1. **Waits for Model Runner** - Polls model-runner's health endpoint until available (up to 60 seconds)
2. **Creates Models** - Calls `/models/create` endpoint for each model in the configuration
3. **Configures Runtime Flags** - Sends runtime flags (like `--jinja` for tool calling support) to `/configure` endpoint
4. **Provides Status API** - Exposes endpoints to check configuration status and proxy requests
5. **Acts as Proxy** - Forwards requests to model-runner for convenience

![model-runner-log-screenshot](./misc/model-runner-log.png)

## Environment Variables

### Required

- **`MODEL_RUNNER_URL`** (default: `http://model-runner:8000`)  
  URL of the model-runner service to configure

- **`MODELS_CONFIG`** (default: `{"models":{}}`)  
  JSON configuration specifying which models to create and their settings
  
  **Example:**
  ```json
  {
    "models": {
      "gemma": {
        "model": "ai/gemma3-qat",
        "runtime_flags": ["--jinja"]
      }
    }
  }
  ```
  
  - `model`: Model identifier for model-runner (required)
  - `runtime_flags`: Array of CLI flags passed to the inference engine (optional)

### Optional

- **`CONFIGURE_ON_STARTUP`** (default: `true`)  
  Whether to automatically configure models on startup

- **`STARTUP_DELAY`** (default: `5.0`)  
  Seconds to wait before starting configuration process

- **`MAX_RETRY_ATTEMPTS`** (default: `5`)  
  Maximum number of retries for HTTP requests to model-runner

- **`RETRY_WAIT_MIN`** (default: `1.0`)  
  Minimum wait time (seconds) between retries

- **`RETRY_WAIT_MAX`** (default: `30.0`)  
  Maximum wait time (seconds) between retries

## Runtime Flags

Runtime flags are passed directly to the model inference engine. Common flags:

- `--jinja` - Enable Jinja2 template support for tool/function calling
- `--log-level debug` - Set logging level
- `--max-tokens 2048` - Set maximum token limit

## API Endpoints

- `GET /health` - Service health check
- `GET /models` - List all configured models
- `GET /models/{name}` - Get specific model status
- `POST /models/configure` - Manually trigger configuration
- `GET|POST|PUT|DELETE|PATCH /proxy/*` - Proxy requests to model-runner

## Example Usage

### Docker Compose

```yaml
services:
  model-runner:
    image: docker/model-runner:latest
    ports:
      - "8000:8000"
  
  model-runner-config:
    image: simon.azurecr.io/model-runner-config:latest
    environment:
      - MODEL_RUNNER_URL=http://model-runner:8000
      - MODELS_CONFIG={"models":{"gemma":{"model":"ai/gemma3-qat","runtime_flags":["--jinja"]}}}
    depends_on:
      - model-runner
```

## Building

```bash
docker build -t model-runner-config .
docker push simon.azurecr.io/model-runner-config:09112025-1504
```

## Quick Start

```bash
uv sync
uv run uvicorn app.main:app --host 0.0.0.0 --port 8080
```

## Dependencies

- FastAPI - Web framework
- httpx - Async HTTP client
- tenacity - Retry logic
- pydantic - Settings management

## License

MIT

"""Client for interacting with Docker model-runner API."""

import logging
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from .config import settings

logger = logging.getLogger(__name__)


class ModelRunnerClient:
    """Client for the Docker model-runner API with retry logic."""

    def __init__(self, base_url=None):
        self.base_url = (base_url or settings.model_runner_url).rstrip("/")
        self.client = httpx.AsyncClient(base_url=self.base_url, timeout=120.0)

    async def close(self):
        await self.client.aclose()

    @retry(
        stop=stop_after_attempt(settings.max_retry_attempts),
        wait=wait_exponential(min=settings.retry_wait_min, max=settings.retry_wait_max),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
        reraise=True,
    )
    async def health_check(self):
        try:
            # Docker model-runner API - list models endpoint
            response = await self.client.get("/models")
            response.raise_for_status()
            return True
        except Exception as e:
            logger.warning(f"Health check failed: {e}")
            return False

    @retry(
        stop=stop_after_attempt(settings.max_retry_attempts),
        wait=wait_exponential(min=settings.retry_wait_min, max=settings.retry_wait_max),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
        reraise=True,
    )
    async def list_models(self):
        # Docker model-runner API - list models
        response = await self.client.get("/models")
        response.raise_for_status()
        return response.json()

    @retry(
        stop=stop_after_attempt(settings.max_retry_attempts),
        wait=wait_exponential(min=settings.retry_wait_min, max=settings.retry_wait_max),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
        reraise=True,
    )
    async def create_model(self, model_source):
        logger.info(f"Creating model: {model_source}")
        # Docker model-runner API - create model (returns streaming response)
        response = await self.client.post(
            "/models/create",
            json={"from": model_source},
            headers={"Content-Type": "application/json"},
            timeout=300.0,  # Model creation can take a while
        )
        response.raise_for_status()
        
        # Response is newline-delimited JSON stream, just confirm it started
        logger.info(f"Model creation started for: {model_source}")
        return {"status": "started", "model": model_source}

    async def get_model_info(self, model_name):
        try:
            # Docker model-runner API - get specific model
            response = await self.client.get(f"/models/{model_name}")
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Error getting model info: {e}")
            return None
    
    async def delete_model(self, model_name):
        """Delete a model."""
        response = await self.client.delete(f"/models/{model_name}")
        response.raise_for_status()
        return response.json()
    
    @retry(
        stop=stop_after_attempt(settings.max_retry_attempts),
        wait=wait_exponential(min=settings.retry_wait_min, max=settings.retry_wait_max),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
        reraise=True,
    )
    async def configure_model(self, model_name: str, runtime_flags: list = None, 
                            context_size: int = None, speculative: dict = None):
        """Configure a model with runtime flags and optional parameters."""
        config_payload = {"model": model_name}
        
        if runtime_flags:
            config_payload["runtime-flags"] = runtime_flags
            logger.info(f"Configuring model '{model_name}' with runtime-flags: {runtime_flags}")
        
        if context_size:
            config_payload["context-size"] = context_size
            logger.info(f"Setting context-size: {context_size}")
        
        if speculative:
            config_payload["speculative"] = speculative
            logger.info(f"Setting speculative config: {speculative}")
        
        logger.info(f"Posting configuration to /engines/_configure")
        response = await self.client.post(
            "/engines/_configure",
            json=config_payload,
            headers={"Content-Type": "application/json"},
            timeout=60.0,
        )
        response.raise_for_status()
        logger.info(f"Model '{model_name}' configured successfully (status: {response.status_code})")
        return response.json() if response.text else {"status": "configured"}
    
    async def test_inference(self, model_name: str):
        """Run a small test inference request to verify model is working."""
        logger.info(f"Running test inference for model '{model_name}'...")
        try:
            response = await self.client.post(
                "/engines/v1/chat/completions",
                json={
                    "model": model_name,
                    "messages": [{"role": "user", "content": "Say 'OK' if you can read this."}],
                    "max_tokens": 10,
                },
                headers={"Content-Type": "application/json"},
                timeout=30.0,
            )
            response.raise_for_status()
            result = response.json()
            
            # Extract and log the response
            if "choices" in result and len(result["choices"]) > 0:
                message = result["choices"][0].get("message", {})
                content = message.get("content", "")
                logger.info(f"✅ Test inference successful. Model response: {content}")
                return {"success": True, "response": content}
            else:
                logger.warning(f"Test inference returned unexpected format: {result}")
                return {"success": False, "error": "Unexpected response format"}
                
        except Exception as e:
            logger.error(f"❌ Test inference failed: {e}")
            return {"success": False, "error": str(e)}
    
    async def proxy_request(self, method: str, path: str, **kwargs):
        """Proxy a request to model-runner."""
        response = await self.client.request(method, path, **kwargs)
        return response

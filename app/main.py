"""Main FastAPI application."""

import logging
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, Response
from .client import ModelRunnerClient
from .config import settings
from .models import HealthResponse, ModelStatus, ConfigurationResult

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

configured_models = {}
client = None


async def configure_models():
    """Configure all models from MODELS_CONFIG."""
    models_dict = settings.get_models_dict()
    logger.info(f"Configuring {len(models_dict)} model(s)")
    
    results = {}
    success_count = 0
    failure_count = 0
    
    for model_name, model_spec in models_dict.items():
        try:
            model_source = model_spec.get("model")
            if not model_source:
                raise ValueError(f"No model source for '{model_name}'")
            
            pull_performed = False
            try:
                existing_models = await client.list_models()
            except Exception as list_error:
                logger.warning(f"Unable to list models before pull: {list_error}")
                existing_models = []

            model_already_present = False
            if isinstance(existing_models, list):
                normalized_target = model_source.split(":")[0]
                for entry in existing_models:
                    tags = entry.get("tags") or []
                    normalized_tags = [tag.split(":")[0] for tag in tags]
                    if model_source in tags or normalized_target in normalized_tags:
                        model_already_present = True
                        break
            else:
                logger.warning(f"Unexpected models response type: {type(existing_models)}")

            if model_already_present:
                logger.info(f"Model '{model_name}' already present on runner, skipping pull")
            else:
                logger.info(f"Creating model '{model_name}' from '{model_source}'")
                await client.create_model(model_source)
                pull_performed = True
            
            # Extract configuration parameters
            runtime_flags = model_spec.get("runtime_flags")
            context_size = model_spec.get("context_size")
            speculative = model_spec.get("speculative")

            config_performed = False
            if runtime_flags or context_size or speculative:
                logger.info(f"Configuring '{model_name}' with parameters:")
                if runtime_flags:
                    logger.info(f"  - runtime_flags: {runtime_flags}")
                if context_size:
                    logger.info(f"  - context_size: {context_size}")
                if speculative:
                    logger.info(f"  - speculative: {speculative}")

                await client.configure_model(
                    model_source,
                    runtime_flags=runtime_flags,
                    context_size=context_size,
                    speculative=speculative
                )
                config_performed = True
            else:
                logger.info(f"No configuration parameters provided for '{model_name}', skipping configure call")

            # Log models currently available after potential updates
            try:
                models_snapshot = await client.list_models()
                if isinstance(models_snapshot, list):
                    logger.info("Current models on model-runner:")
                    for entry in models_snapshot:
                        tags = entry.get("tags") or []
                        config = entry.get("config") or {}
                        size = config.get("size")
                        parameters = config.get("parameters")
                        logger.info(f"  - tags={tags}, size={size}, parameters={parameters}")
                else:
                    logger.warning(f"Unexpected snapshot response type: {type(models_snapshot)}")
            except Exception as snapshot_error:
                logger.warning(f"Unable to list models after configuration: {snapshot_error}")

            if pull_performed or config_performed:
                logger.info("Waiting 120 seconds before running test inference to allow runner to stabilize")
                await asyncio.sleep(120)

            # Run test inference
            logger.info(f"Running test inference for '{model_name}'...")
            test_result = await client.test_inference(model_source)
            if test_result.get("success"):
                logger.info(f"✅ Test inference passed: {test_result.get('response')}")
            else:
                logger.warning(f"⚠️ Test inference failed: {test_result.get('error')}")
            
            status = ModelStatus(
                name=model_name,
                source=model_source,
                configured=True,
                error=None,
            )
            results[model_name] = status
            configured_models[model_name] = status
            success_count += 1
            logger.info(f"✅ Model '{model_name}' configured successfully")
            
        except Exception as e:
            logger.error(f"❌ Failed to configure '{model_name}': {e}")
            status = ModelStatus(
                name=model_name,
                source=model_spec.get("model", "unknown"),
                configured=False,
                error=str(e),
            )
            results[model_name] = status
            configured_models[model_name] = status
            failure_count += 1
    
    return ConfigurationResult(
        success=failure_count == 0,
        models_configured=success_count,
        models_failed=failure_count,
        details=results,
    )


async def startup_configuration():
    """Run configuration on startup."""
    if not settings.configure_on_startup:
        logger.info("Startup configuration disabled")
        return
    
    logger.info(f"Waiting {settings.startup_delay}s before configuration...")
    await asyncio.sleep(settings.startup_delay)
    
    # Wait for model-runner
    logger.info("Waiting for model-runner...")
    for i in range(12):  # 60 seconds total
        if await client.health_check():
            logger.info("✅ Model-runner is available")
            break
        await asyncio.sleep(5.0)
    else:
        logger.error("❌ Model-runner not available after 60s")
        return
    
    # Configure models
    result = await configure_models()
    if result.success:
        logger.info(f"🎉 Configuration complete: {result.models_configured} model(s)")
    else:
        logger.warning(
            f"⚠️ Configuration with errors: {result.models_configured} OK, {result.models_failed} failed"
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global client
    logger.info("🚀 Starting model-runner-config service")
    logger.info(f"Model runner URL: {settings.model_runner_url}")
    
    client = ModelRunnerClient()
    asyncio.create_task(startup_configuration())
    
    yield
    
    logger.info("👋 Shutting down")
    await client.close()


app = FastAPI(
    title="Model Runner Config Service",
    description="Configuration service for model-runner",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    if client is None:
        raise HTTPException(503, detail="Service not initialized")
    
    model_runner_available = await client.health_check()
    return HealthResponse(
        status="healthy" if model_runner_available else "degraded",
        model_runner_available=model_runner_available,
        configured_models=len(configured_models),
    )


@app.get("/models")
async def list_models():
    """List configured models."""
    return {
        "models": list(configured_models.values()),
        "count": len(configured_models),
    }


@app.get("/models/{model_name}", response_model=ModelStatus)
async def get_model(model_name: str):
    """Get specific model status."""
    if model_name not in configured_models:
        raise HTTPException(404, detail=f"Model '{model_name}' not found")
    return configured_models[model_name]


@app.post("/models/configure", response_model=ConfigurationResult)
async def trigger_configure():
    """Trigger model configuration."""
    if client is None:
        raise HTTPException(503, detail="Service not initialized")
    return await configure_models()


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "model-runner-config",
        "version": "0.1.0",
        "model_runner_url": settings.model_runner_url,
        "endpoints": {
            "health": "/health",
            "models": "/models",
            "configure": "/models/configure",
            "proxy": "/proxy/*",
        },
    }


@app.api_route("/proxy/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy_to_model_runner(request: Request, path: str):
    """Proxy requests to model-runner."""
    if client is None:
        raise HTTPException(503, detail="Service not initialized")
    
    # Get request body if present
    body = None
    if request.method in ["POST", "PUT", "PATCH"]:
        body = await request.body()
    
    # Proxy the request
    try:
        response = await client.proxy_request(
            method=request.method,
            path=f"/{path}",
            content=body,
            headers=dict(request.headers),
        )
        
        # Return response with same status code and headers
        return Response(
            content=response.content,
            status_code=response.status_code,
            headers=dict(response.headers),
        )
    except Exception as e:
        logger.error(f"Proxy error: {e}")
        raise HTTPException(502, detail=f"Error proxying to model-runner: {str(e)}")

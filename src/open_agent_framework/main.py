from open_agent_framework.routes.chat import chat_router
from fastapi import FastAPI
import logging
from fastapi.concurrency import asynccontextmanager

from open_agent_framework.client.ollama_client import OllamaWrapper
from open_agent_framework.routes.task import task_router
from open_agent_framework.harness.maestro import Maestro

AGENTS_CONFIG = "agents_config.json"

local_ollama: OllamaWrapper = OllamaWrapper()

logging.basicConfig(level=logging.INFO)
logger: logging.Logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    await local_ollama.ensure_running()
    # Initialize maestro
    app.state.maestro = await Maestro.from_config(local_ollama, AGENTS_CONFIG)
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(task_router)
app.include_router(chat_router)


@app.get("/models")
async def get_models():
    return await local_ollama.get_models()  
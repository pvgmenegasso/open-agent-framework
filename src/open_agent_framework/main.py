from fastapi import FastAPI
import logging
from fastapi.concurrency import asynccontextmanager
from ollama import ChatResponse, GenerateResponse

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

@app.post("/chat")
async def chat_with_model(prompt: str, agent: str):
    response : ChatResponse = await local_ollama.generate_chat_response(
        prompt=prompt,
        agent=agent
    )
    return response

@app.post("/chatstream")
async def stream_chat_with_model(prompt: str, agent: str):
    print(f"received chat request with {agent} on prompt {prompt}")
    stream_list = [stream for stream in await chat_streamer(
        prompt=prompt,
        agent=agent
    )]
    print([stream.response for stream in stream_list])
    return {"stream" : stream_list}
        

@app.get("/models")
async def get_models():
    return await local_ollama.get_models()  

async def chat_streamer(prompt: str, agent: str) -> list[GenerateResponse]:
    stream = local_ollama.stream_response(
        messages={
            'role' : 'user',
            'content': prompt
        },
        agent=agent
    )
    output: list[GenerateResponse] = list()
    async for chunk in stream:
        output.append(chunk)
    return output
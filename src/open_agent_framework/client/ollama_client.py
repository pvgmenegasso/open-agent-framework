from typing_extensions import Mapping
from open_agent_framework.harness.agents import AgentSpec
from open_agent_framework.harness.workflow import ChatHistory
import asyncio
import math
from os import popen
import json
from typing import ClassVar, TextIO, Any
from pydantic import BaseModel, ConfigDict
from ollama import AsyncClient, ProcessResponse,  chat, ChatResponse, Options
from open_agent_framework.harness.model import Model
import logging
logger: logging.Logger = logging.getLogger(__name__)

def to_gb(bytes: int) -> float:
    return round(bytes/math.pow(10,9), ndigits=1)

class OllamaWrapper(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)


    output: ClassVar[TextIO]
    models:  ClassVar[list[Model]]
    ollama_client: ClassVar[AsyncClient] = AsyncClient()
    

    @classmethod
    async def ensure_running(cls):
        try:
            if await cls.__is_running():
                return
            # wait briefly for server to come up
            for _ in range(10):
                await asyncio.sleep(0.5)
                if await cls.__is_running():
                    print("Ollama started successfully.")
                    print(cls.output.read())
                    return
        except FileNotFoundError:
            raise RuntimeError("Ollama binary not found. Install it first.")
        except Exception as exc:
            print(exc)
    @classmethod
    async def __is_running(cls) -> bool:
        is_running:bool = False
        try:
            cls.__get_models()
            is_running = True
        except Exception as exc:
            print(exc)
            is_running = False

        return is_running
    @classmethod
    def __get_models(cls):  
        models_raw = popen(
            cmd="curl 0.0.0.0:11434/api/tags"
        ).readlines()
        response_objs : list[Model] = list()
        try:
            models_json = json.loads(models_raw[0])
            for model in models_json["models"]:
                response_objs.append(
                Model(
                    name=model["name"],
                    id = model["digest"],
                    size= f"{round(number=model["size"]/(math.pow(10,9)), ndigits=1)}GB",
                    modified=model["modified_at"]
                )
            )
        except Exception as e:
            raise RuntimeError(f"Ollama backend not started {e.with_traceback()}")
        cls.models = response_objs
        return cls.models

    async def get_models(self) -> list[Model]:
        models: list[Model]
        try:
            return OllamaWrapper.__get_models()
        except Exception as e:
            print(e)

    async def _pull(self, model: str):
        last_completed: int | None = None
        async for progress in await self.ollama_client.pull(model, stream=True):
            if progress.completed is not None and progress.total is not None:
                if last_completed is None or last_completed != to_gb(progress.completed):
                    logger.info(f"{model} --> {progress.status} | {to_gb(progress.completed)}/{to_gb(progress.total)}GB")
                    last_completed = to_gb(progress.completed)

    async def pull_models(self, model_list: list[str]):
        await asyncio.gather(*(self._pull(m) for m in set(model_list)))

    async def get_running_models(self):
        response: ProcessResponse
        response = await self.ollama_client.ps()
        return response

    async def stream_response(
        self, 
        messages: ChatHistory, 
        agent: AgentSpec, 
        think: bool = True,
        format: BaseModel | None = None):

        options: None | Options = None

        if agent.num_ctx is not None:
            options = Options(
                num_ctx=agent.num_ctx
            )
            
        response_stream = await self.ollama_client.chat(
            model=agent.model,
            messages=messages,
            format=format,
            think=think,
            stream=True,
            options=options
        )
        async for chunk in response_stream:
            logger.info(chunk.message.content) if chunk.message.content != "" else None
            yield chunk

    async def generate_chat_response(self, prompt: str, agent:  str) -> ChatResponse:
        current_models  = await self.get_models()
        model_names = [model.name.split(":")[0] for model in current_models]
        if agent in model_names:
            return chat(
                model=agent,
                messages=[
                    {
                        'role': 'user',
                        'content': prompt
                    }
                ]
            )
        else:
            raise AttributeError(f"Agent {agent} not found")
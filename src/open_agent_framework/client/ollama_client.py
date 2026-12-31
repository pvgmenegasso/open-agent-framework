
from open_agent_framework.harness.tools import run_command
import ollama._types
from open_agent_framework.harness.context import budget, size, summarize, as_text, HEADER
from open_agent_framework.harness.agents import AgentSpec
from open_agent_framework.harness.workflow import ChatHistory
import asyncio
import math
import json
from typing import ClassVar, TextIO
from pydantic import BaseModel, ConfigDict
from ollama import AsyncClient, ProcessResponse, Options, Message, ShowResponse
from open_agent_framework.harness.model import Model
import logging
from httpx import get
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
        # models_raw = popen(
        #     cmd="curl 0.0.0.0:11434/api/tags"
        # ).readlines()
        models_raw: str= get(
            url="http://0.0.0.0:11434/api/tags"
        ).text
        response_objs : list[Model] = list()
        try:
            models_json = json.loads(models_raw.strip("\'"))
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
        format: BaseModel | None = None) -> Message:

        options: None | Options = None

        if agent.num_ctx is not None:
            options = Options(
                num_ctx=agent.num_ctx
            )

        tools = [run_command]
        if len(agent.tools) > 0:
            for tool in agent.tools:
                if tool not in [tool.__name__ for tool in tools]:
                    raise RuntimeError(f"tool {tool} not found")
        else:
            tools = None
            
        response = await self.ollama_client.chat(
            model=agent.model,
            messages=messages,
            format=format,
            think=agent.think,
            tools=tools,
            options=options
        )

        return response.message

    async def fit(self, agent: AgentSpec, summarizer: AgentSpec, messages: list) -> None:
        """Shrink messages in place if they are too big for the agent.

        messages[0] is the system prompt and messages[1] the task. Everything after
        them is history, which is summarized first.
        """
        limit: int = budget(agent)
        if size(messages) <= limit:
            return
        logger.info("Context of %s is too big (%d/%d chars), summarizing", agent.name, size(messages), limit)

        if history := messages[2:]:
            room = max(limit - size(messages[:2]), limit // 4) - len(HEADER)
            summary = await summarize(self, summarizer, "\n\n".join(map(as_text, history)), room)
            messages[2:] = [{"role": "user", "content": HEADER + summary}]

        if size(messages) > limit:  # the task alone is too big
            room = limit - size([messages[0], *messages[2:]])
            task = await summarize(self, summarizer, messages[1]["content"], room)
            messages[1] = {"role": "user", "content": task}

    async def prompt_model(        
        self, 
        messages: ChatHistory, 
        agent: AgentSpec,
        summarizer: AgentSpec, 
        format: BaseModel | None = None
    ) -> Message:
        await self.fit(
            summarizer=summarizer,
            agent=agent,
            messages=messages
        )

        message: Message = await self.stream_response(
            messages=messages,
            agent=agent,
            format=format
        )

        messages += {
            'role' : 'assistant',
            'content' : message.content
        }

        return message

    async def get_model_properties(self, model: AgentSpec)-> ShowResponse:
        return await self.ollama_client.show(model=model.model)

    async def validate_config(self, agent: AgentSpec) -> bool:
        spec: ShowResponse = await self.get_model_properties(agent)
        if len(agent.tools) > 0:
            if "tools" not in spec.capabilities:
                logger.error(f"{agent.name} uses {agent.model} which has no tools capability")
                return False
        if agent.think:
            if "thinking" not in spec.capabilities:
                logger.error(f"{agent.name} uses {agent.model} which has no thinking capability")
                return False
        return True
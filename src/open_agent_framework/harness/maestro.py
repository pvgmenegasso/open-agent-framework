from ollama._types import Message
from typing import Any
from typing import Callable
from open_agent_framework.harness.workflow import Task, Workflow, ChatHistory, Step
from open_agent_framework.harness.tools import Tools
from pathlib import Path
import json
import logging
from open_agent_framework.harness.agents import AgentSpec, Rooster
from open_agent_framework.client.ollama_client import OllamaWrapper
from typing import Literal

logger: logging.Logger = logging.getLogger(__name__)

maestro_system_prompt: str = """You are a planning agent. Coordinating a set of sub agents, which act in cohesion to solve a task. You do not solve tasks yourself; you decide which agents should be involved and in what order. After each step, you will receive the agent's output and return a revised plan. When done reply with an empy plan object. Each plan step has:
- agent: the agent's name only
- prompt: only the instruction for that agent. Never copy the agent list into it.
- output: LEAVE EMPTY, Will be populated by the agent's output
Example step: {{"agent": "researcher", "prompt": "Find an easy cupcake recipe."}}
You have the following agents to resolve your tasks, Separated by dot in the following format: <name> | <model> | <short description> | <tools>
{agents}
You answer only with a Task object
"""

# maestro_system_prompt = """You are a planner. You do not solve tasks yourself.
# Choose which agents should work on the user's task, and in what order.

# Each plan step has:
# - agent: the agent's name only
# - prompt: only the instruction for that agent. Never copy the agent list into it.

# Example step: {{"agent": "researcher", "prompt": "Find an easy cupcake recipe."}}

# Available agents (for your information only):
# {agents}
# """


class Maestro:
    def __init__(
        self,
        ollama: OllamaWrapper,
        rooster: Rooster,
        history: ChatHistory = list()
    ):
        self._ollama: OllamaWrapper = ollama
        self._rooster: Rooster = rooster
        self._history: ChatHistory = history

    @classmethod
    async def from_config(
        cls,
        ollama: OllamaWrapper,
        path: str
    ) -> Maestro:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        agents: list[AgentSpec] = [AgentSpec(**agent_data) for agent_data in data["agents"]]
        rooster = Rooster(
            agents=agents,
            router_agent=data.get("router_agent"),
            summarizer=data.get("summarizer")
        )
        # Check if models exist
        models =  await ollama.get_models()
        missing_models: list[str] = list()
        for agent in rooster.values():
            if agent.model not in [model.name for model in models]:
                missing_models.append(agent.model)
                # Watn model not found
                logger.warn(f"{agent.model} not found, will mark for pull")
        if len(missing_models) > 0:
            try:
                await ollama.pull_models(set(missing_models))
            except:
                raise ValueError(f"Model {agent.model} not available")

        logger.info("Loaded config")
        rooster.router_agent.system_prompt = maestro_system_prompt
        # Maestro has no tools
        rooster.router_agent.tools = list()
        maestro = cls(
            ollama=ollama, 
            rooster=rooster
        )
        logger.info(maestro)

        validate = [await ollama.validate_config(model) for model in maestro._rooster.values()]
        logger.info(validate)
        if False in validate:
            raise RuntimeError("Wrong spec")

        return maestro

    def __str__(self) -> str:
        return f"""
            OLLAMA: {self._ollama}
            ROOSTER: {self._rooster}
            HISTORY: {self._history}
        """

    async def maestro_prompt(self, messages: ChatHistory) -> Task:

        response_content: Message = await self._ollama.prompt_model(
            agent=self._rooster.router_agent,
            summarizer=self._rooster.summarizer,
            messages=messages,
            format=Task.model_json_schema()
        )

        logger.info(response_content.content)

        self._history = messages

        return Task.model_validate_json(response_content.content)
        
    async def init_task(self, task: str) -> Task:
        system_prompt: str = self._rooster.router_agent.system_prompt.format(
            agents=self._rooster.spec_for_router()
        )
        messages: ChatHistory = [
            {
                'role': 'system',
                'content': system_prompt,
            },
            {
                'role': 'user',
                'content': task
            }
        ]

        return await self.maestro_prompt(messages=messages)

    async def init_workflow(self, task: str) -> Workflow:
        first_task: Task = await self.init_task(task=task)
        return Workflow(
            initial_prompt=task,
            tasks=[first_task],
            agents_history=[self._rooster.router_agent.name],
        )

    async def run_step(self, step: Step) -> ChatHistory:
        response_content = ""
        response_tools = ""
        
        agent: AgentSpec = self._rooster[step.agent]
        
        system_prompt: str = agent.system_prompt

        messages: ChatHistory = [
            {
                'role' : 'system',
                'content' : system_prompt
            },
            {
                'role'  : 'user',
                'content' : step.prompt
            }
        ]

        response = await self._ollama.stream_response(
            agent=agent,
            messages=messages
        )
        
        # Add the assistant message with tool calls to the conversation
        messages.append(response.message)

        if response.message.tool_calls:
            
            tools: dict[str, Callable[[str], str]] = {tool.__name__ : tool for tool in Tools.tool_list}
            logger.info(tools)

            # There may be multiple tool calls in the response
            for tool in response.message.tool_calls:
                # Ensure the function is available, and then call it
                
                if function_to_call := tools[tool.function.name]:
                    logger.info('Calling function:', tool.function.name)
                    logger.info('Arguments:', tool.function.arguments)
                    output: str = function_to_call(**tool.function.arguments)
                    logger.info('Function output:', output)
                else:
                    logger.info('Function', tool.function.name, 'not found')
                    output = 'Function not found'

                # Add each tool result as a separate message
                messages.append({'role': 'tool', 'content': str(output), 'tool_name': tool.function.name})

        return messages

    async def run_task(self, task: Task): 
        has_plan: bool = True if len(task.plan) > 0 else False
        while has_plan:
            step: Step = task.plan.pop()
            self._history += await self.run_step(step)
            task = self.maestro_prompt(
                messages=self._history
            )
            has_plan = True if len(task.plan) > 0 else False

    async def run_workflow(
        self,
        task: str,
        id: str,
        agents: list[str] | None = None
    ):
        if agents is not None:
            unknown = [n for n in agents if n not in self._agents]
            if unknown:
                raise ValueError(f"Unknown agent(s) {unknown}. Known agents: {self._agents}")

        stopped: Literal['Done', 'all requested agents ran'] = "all requested agents ran" if agents is not None else "Done"

        workflow: Workflow = await self.init_workflow(
            task=task
        )

        for task in workflow.tasks:
            await self.run_task(task)


        # for i in range(limit):
        #     name: str | None
        #     if agents is not None:
        #         name, router_reply = agents[i], "(forced)"
        #     else:
        #         router_reply = await self._ask_router(task, history, steps, think)
        #         name = self._parse_choice(router_reply, allow_stop=bool(steps))
        #         logger.info("step %d: router said %r -> %s", i + 1, router_reply[:80], name or "stop")
        #         if name is None:
        #             stopped = f"router replied {router_reply[:100]!r}"
        #             break

        #     spec = self._agents[name]
        #     prompt = self._agent_prompt(spec, task, history, steps)
        #     output, tool_calls = await self._run_agent(spec, prompt, think)
        #     steps.append(StepResult(spec.name, spec.model, prompt, output, router_reply, tool_calls))

        # final = steps[-1].output if steps else ""
        # if self._memory and steps:
        #     await self._remember(session_id, "user", task)
        #     await self._remember(session_id, steps[-1].agent, final)

        return {
            "session_id": "DUMY",
            "chosen_order": [plan.agent for plan in workflow.tasks[0].plan],
            "steps": [plan for plan in workflow.tasks[0].plan],
            "final_output": self._history,
            "stopped": stopped,
        }
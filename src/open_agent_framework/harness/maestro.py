from open_agent_framework.harness.workflow import Task, Workflow, ChatHistory
from pathlib import Path
import json
import logging
from open_agent_framework.harness.agents import AgentSpec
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
        agents: list[AgentSpec],
        router_agent: AgentSpec,
        history: ChatHistory = list()
    ):
        self._ollama: OllamaWrapper = ollama
        self._agents: list[AgentSpec] = agents
        self._router_agent = router_agent
        self._history: ChatHistory = history

    @classmethod
    async def from_config(
        cls,
        ollama: OllamaWrapper,
        path: str
    ) -> Maestro:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        agents: dict[str, AgentSpec] = {properties["name"]: AgentSpec(**properties) for properties in data["agents"]}

        # Check if models exist
        models =  await ollama.get_models()
        missing_models: list[str] = list()
        for agent in agents.items():
            if agent[1].model not in [model.name for model in models]:
                missing_models.append(agent[1].model)
                # Watn model not found
                logger.warn(f"{agent[1].model} not found, will mark for pull")
            try:
                await ollama.pull_models(set(missing_models))
            except:
                raise ValueError(f"Model {agent.model} not available")

        logger.info("Loaded config")
        router_agent: AgentSpec = agents.pop(data.get("router_agent"))
        router_agent.system_prompt = maestro_system_prompt
        maestro = cls(ollama, agents.values(), router_agent)
        logger.info(maestro)
        return maestro

    async def init_task(self, task: str, think: bool) -> Task:
        logger.info("")
        logger.info("="*30)
        logger.info("SYSTEM PROMPT")
        system_prompt: str = self._router_agent.system_prompt.format(agents=AgentSpec.spec_for_router(self._agents))
        logger.info(system_prompt)
        logger.info("USER PROMPT:")
        logger.info(task)
        logger.info("="*30)
        logger.info("")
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
        response_content = ""
        async for chunk in self._ollama.stream_response(
            agent=self._router_agent,
            messages=messages,
            format=Task.model_json_schema(),
            think=think
        ):
            response_content += chunk.message.content or ""

        messages.append(
            {
                'role' : 'assistant',
                'content': response_content
            }
        )

        self._history = messages

        output_task: Task = Task.model_validate_json(response_content)

        logger.info(output_task)

        return output_task

        # if response.message.tool_calls:
        #     # There may be multiple tool calls in the response
        #     # Add the assistant message with tool calls to the conversation
        #     messages.append(response.message)

        #     for tool in response.message.tool_calls:
        #     # Ensure the function is available, and then call it
        #     if function_to_call := available_functions.get(tool.function.name):
        #         print('Calling function:', tool.function.name)
        #         print('Arguments:', tool.function.arguments)
        #         output = function_to_call(**tool.function.arguments)
        #         print('Function output:', output)
        #     else:
        #         print('Function', tool.function.name, 'not found')
        #         output = 'Function not found'

        #     # Add each tool result as a separate message
        #     messages.append({'role': 'tool', 'content': str(output), 'tool_name': tool.function.name})

        #     # Get final response from model with all tool call results
        #     final_response = await client.chat('llama3.1', messages=messages)
        #     print('Final response:', final_response.message.content)

        # else:
        #     print('No tool calls returned from model')

    async def init_workflow(self, task: str, think: bool) -> Workflow:
        first_task = await self.init_task(task=task, think=think)
        return Workflow(
            initial_prompt=task,
            tasks=[first_task],
            agents_history=[self._router_agent.name],
        )
    
    async def run_task(
        self,
        task: str,
        id: str,
        think: bool = True,
        agents: list[str] | None = None
    ):
        if agents is not None:
            unknown = [n for n in agents if n not in self._agents]
            if unknown:
                raise ValueError(f"Unknown agent(s) {unknown}. Known agents: {self._agents}")

        stopped: Literal['Done', 'all requested agents ran'] = "all requested agents ran" if agents is not None else "Done"

        workflow: Workflow = await self.init_workflow(
            task=task,
            think=think
        )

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
            "final_output": workflow.tasks[0].initial_reasoning,
            "stopped": stopped,
        }
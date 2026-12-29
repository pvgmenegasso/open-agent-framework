from pathlib import Path
import asyncio
import json
import logging
from open_agent_framework.harness.agents import AgentSpec

logger = logging.getLogger(__name__)

class Maestro:
    def __init__(
        self,
        ollama: OllamaWrapper,
        agents: list[AgentSpec],
        router_agent: str
    ):
        if router_agent not in {a.name for a in agents}:
            raise ValueError(f"router_agent '{router_agent}' is not in the agent list")
        self._ollama = ollama
        self._agents = agents
        self._router_agent = router_agent

    @classmethod
    async def from_config(
        cls,
        ollama: OllamaWrapper,
        path: str
    ) -> Maestro:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        agents: list[AgentSpec] = [AgentSpec(**properties) for properties in data["agents"]]

        # Check if models exist
        models =  await ollama.get_models()
        missing_models: list[str] = list()
        for agent in agents:
            if agent.model not in [model.name for model in models]:
                missing_models.append(agent.model)
                # Watn model not found
                logger.warn(f"{agent.model} not found, will mark for pull")
            try:
                await ollama.pull_models(set(missing_models))
            except:
                raise ValueError(f"Model {agent.model} not available")

        logger.info("Loaded config")
        maestro = cls(ollama, agents, data.get("router_agent"))
        logger.info(maestro)
        return maestro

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

        steps: list[str]
        stopped = "all requested agents ran" if agents is not None else "Done"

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
            "chosen_order": ["DUMMY"],
            "steps": ["DUMMY"],
            "final_output": "DUMMY",
            "stopped": stopped,
        }
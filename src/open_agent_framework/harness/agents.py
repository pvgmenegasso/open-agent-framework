from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)

BUCKETS = (4096, 8192, 16384, 32768)

@dataclass
class AgentSpec:
    name: str
    description: str
    model: str
    system_prompt: str = ""
    tools: list[str] = field(default_factory=list)
    num_ctx: int | None = None  # default context bucket for this role
    think: bool | None = None  # thinking mode; None = model default

    def router_format(self) -> str:
        return f"{self.name} | {self.model} | {self.description} | {self.tools}"

    def __str__(self):
        return f"""
        =============================
        ||  {self.name.upper()}     |
        =============================
            description: {self.description} 
            model: {self.model} 
            system_prompt: {self.system_prompt} 
            tools: {self.tools} 
            num_ctx: {self.num_ctx} 
            think: {self.think} 
        """



class Rooster(dict[str, AgentSpec]):
    def __init__(
        self, 
        agents: list[AgentSpec],
        router_agent: str,
        summarizer: str) -> AgentSpec:
        agents_dict: dict[str, AgentSpec] = {agent.name:agent for agent in agents}
        self.router_agent: AgentSpec = agents_dict.pop(router_agent)
        self.summarizer: AgentSpec = agents_dict.pop(summarizer)
        super().__init__(agents_dict)

    def spec_for_router(self) -> str:
        return ".".join([agent.router_format() for agent in self.values()])

    def __str__(self) -> str:
        endstr = f"""
            ROOSTER

                ROUTER: {self.router_agent}

                SUMMARIZER: {self.summarizer}

                AGENTS:
                [ 
        """
        for agent in self.values():
            endstr += f"""
                    {agent}
            """

        return endstr
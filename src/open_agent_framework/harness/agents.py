from dataclasses import dataclass, field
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

    @classmethod
    def spec_for_router(cls, agents: list[AgentSpec]) -> str:
        return ".".join([agent.router_format() for agent in agents])


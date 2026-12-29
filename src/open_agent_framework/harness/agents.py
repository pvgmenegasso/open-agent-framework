from dataclasses import dataclass, field
BUCKETS = (4096, 8192, 16384, 32768)

@dataclass
class AgentSpec:
    name: str
    description: str
    model: str
    system_prompt: str = ""
    tools: list[str] = field(default_factory=list)
    num_ctx: int = BUCKETS[0]  # default context bucket for this role
    think: bool | None = None  # thinking mode; None = model default


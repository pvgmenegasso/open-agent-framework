from pydantic import AliasChoices, BaseModel, Field

DEFAULT_TASK_ID = "SomeTask"

class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1)
    # Ollama model name; "agent" is accepted for backwards compatibility.
    model: str = Field(min_length=1, validation_alias=AliasChoices("model", "agent"))
    # Ollama thinking mode for this call; None = model default. Thinking is
    # returned separately (message.thinking / {"thinking": ...} lines).
    think: bool | None = None

class TaskRequest(BaseModel):
    task: str = Field(min_length=1)
    id: str = DEFAULT_TASK_ID
    # Skip the router and run exactly these agents, in order.
    agents: list[str] | None = None
    # Override agents' thinking mode: one value for all, or {"agent": bool}.
    think: bool | dict[str, bool] | None = None

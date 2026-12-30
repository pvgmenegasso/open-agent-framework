from typing import Literal
from pydantic import BaseModel, Field
import datetime

type ChatHistory = list[(dict, (dict(Literal["role"], Literal["system"], Literal["user"]|Literal["assistant"]), dict(Literal["content"], str)))]


class Workflow(BaseModel):
    """ A workflow is a series of tasks and also contains metadata
    """
    initial_prompt: str
    tasks: list[Task] = Field(default_factory=list)
    agents_history: list[str] = Field(default_factory=list)
    tools_history: list[str] = Field(default_factory=list)
    start_date: datetime.datetime = Field(default_factory=datetime.datetime.now)
    end_date: datetime.datetime | None = None


class Task(BaseModel):
    """ A task is an initial reasoning to some prompt and an associated list
    of steps, which is the plan to execute the task
    """
    initial_reasoning: str
    plan: list[Step] = Field(default_factory=list)

class Step(BaseModel):
    """ A step is one part of a task execution. each step corresponds to an
    agent receiving a prompt and either outputting a response or calling a tool

    Args:
        prompt: str 
            The input for this agent to process
        agent: str
            Agent name
        result: str | None
            Optional result of the step
    """    
    prompt: str = Field(description="Instruction for this agent to execute, no agent name model or tool")
    agent: str = Field(description="Agent name only, e.g. 'reseearcher'")
    result: str | None = Field(description="Output of the step, Reserved for the agents output,", init=False) # Output of executed task, if tool then call tool
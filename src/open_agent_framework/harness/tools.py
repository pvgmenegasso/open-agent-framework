from typing import Any
from typing_extensions import Callable
from pydantic import BaseModel
from os import popen

def run_command(command: str)   -> str:
    """Run a command inside a linux machine

    Args:
        command (str): The command to run

    Returns:
        str: The output of the command
    """
    return "".join(
        popen(
            cmd=command
        ).readlines()
    )


class Tools(BaseModel):
    tool_list: list[Callable[Any, Any]] = [
        run_command
    ]
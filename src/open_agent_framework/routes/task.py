import logging
from fastapi import APIRouter, Depends, Request
from typing import Annotated
from open_agent_framework.client.request_models import TaskRequest
from open_agent_framework.harness.maestro import Maestro

task_router = APIRouter(prefix="/task")
logger = logging.getLogger(__name__)

@task_router.post("/run")
async def maestro_run(body: TaskRequest, request: Request):
    """
    Run a task. The router picks agents one at a time and stops when done.
    `agents` skips the router; memory is per `session_id`.
    """
    logger.info("run_task task=%r session=%s agents=%s", body.task, body.id, body.agents)
    try:
        return await request.app.state.maestro.run_task(
            task=body.task, 
            id=body.id, 
            agents=body.agents, 
            think=body.think
        )
    except ValueError as exc:  # unknown agent name etc.
        raise HTTPException(status_code=400, detail=str(exc)) from exc

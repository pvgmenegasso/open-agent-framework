
from ollama import ChatResponse, GenerateResponse
from fastapi import APIRouter, Request

chat_router = APIRouter(prefix="/chat")

@chat_router.post("/")
async def chat_with_model(prompt: str, agent: str, request: Request):
    response : ChatResponse = await request.app.maestro._ollama.stream_response(
        prompt=prompt,
        agent=agent
    )
    return response

@chat_router.post("/stream")
async def stream_chat_with_model(prompt: str, agent: str, request: Request):
    print(f"received chat request with {agent} on prompt {prompt}")
    stream_list = [stream for stream in await chat_streamer(
        prompt=prompt,
        agent=agent
    )]
    print([stream.response for stream in stream_list])
    return {"stream" : stream_list}
        
async def chat_streamer(prompt: str, agent: str, request: Request) -> list[GenerateResponse]:
    stream = request.app.maestro._ollama.stream_response(
        messages={
            'role' : 'user',
            'content': prompt
        },
        agent=agent
    )
    output: list[GenerateResponse] = list()
    async for chunk in stream:
        output.append(chunk)
    return output
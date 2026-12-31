"""Keeps a conversation inside an agent's context window"""
from open_agent_framework.harness.agents import AgentSpec
import logging

from ollama import AsyncClient

MAX_CHARS = 40_000 

def clip(text: str, limit: int = MAX_CHARS) -> str:
    """Keep the start and the end of a long text (errors are usually at the end),
    so that it does not push everything else out of the model's context.
    """
    if len(text) <= limit:
        return text
    half = max(limit // 2 - 10, 0)
    return f"{text[:half]}\n[... cut ...]\n{text[len(text) - half:]}"

logger = logging.getLogger(__name__)

CHARS_PER_TOKEN = 3  # a cautious estimate, real text is usually 3 to 4
INPUT_SHARE = 0.7  # the rest is left for tool definitions and the reply
DEFAULT_NUM_CTX = 4096  # assumed when an agent does not set num_ctx
SUMMARY_PASSES = 3
HEADER = "Summary of the work so far, shortened to fit (not from the user):\n"


def budget(agent: AgentSpec) -> int:
    """How many characters of messages this agent can take"""
    return int((agent.num_ctx or DEFAULT_NUM_CTX) * INPUT_SHARE) * CHARS_PER_TOKEN


def as_dict(message) -> dict:
    """Messages are either our own dicts or replies from Ollama"""
    return message if isinstance(message, dict) else message.model_dump(exclude_none=True)


def size(messages: list) -> int:
    return sum(
        len(str(value))
        for message in messages
        for key, value in as_dict(message).items()
        if key != "role"
    )


def as_text(message) -> str:
    data = as_dict(message)
    calls = data.get("tool_calls") or ""
    return f"[{data['role']}] {data.get('content') or ''} {calls}".strip()


async def summarize(client: AsyncClient, summarizer: AgentSpec, text: str, max_chars: int) -> str:
    """Shorten text to max_chars. Text too big for the summarizer goes in pieces."""
    piece_size = budget(summarizer) - len(summarizer.system_prompt) - 200
    for _ in range(SUMMARY_PASSES):
        if len(text) <= max_chars:
            return text
        pieces = [text[i:i + piece_size] for i in range(0, len(text), piece_size)]
        share = max_chars // len(pieces)
        summaries = []
        for piece in pieces:
            reply = await client.prompt_model(client, summarizer, [
                {"role": "system", "content": summarizer.system_prompt},
                {"role": "user", "content": f"Shorten to under {share // 6} words:\n\n{piece}"},
            ])
            summaries.append(reply.content or clip(piece, share))
        text = "\n".join(summaries)
    # The model would not get it short enough: cut, so that it always fits
    return text if len(text) <= max_chars else clip(text, max_chars - 20)




FROM python:3.14-slim as base
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
COPY src /home
COPY agents_config.json /home/src/open_agent_framework
COPY pyproject.toml /home
COPY uv.lock /home 
RUN cd /home && \
    uv sync --frozen --no-install-project



FROM base as prod
COPY . . 
RUN uv sync --frozen
CMD ["/home/.venv/bin/fastapi", "run", "/src/open_agent_framework/main.py", "--port", "9999", "--host", "0.0.0.0"]

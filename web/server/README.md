# Gluecksschwein Server

FastAPI backend for the web port. The server owns all room, round, trick, hand, and scoring state.

## Commands

```sh
uv sync
uv run uvicorn gluecksschwein_server.main:app --reload
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
```

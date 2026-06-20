# Gluecksschwein Server

FastAPI backend for the web port. The server owns all room, round, trick, hand, and scoring state.

## Prerequisites

- Python `>=3.13`
- [`uv`](https://docs.astral.sh/uv/)

## Local Development

Install dependencies:

```sh
uv sync
```

Start the API server:

```sh
uv run uvicorn gluecksschwein_server.main:app --reload
```

The backend listens on `http://localhost:8000`.

Useful endpoints:

- `GET /health`
- `POST /rooms`
- `POST /rooms/{roomCode}/join`
- `GET /rooms/{roomCode}`
- `GET /ws/rooms/{roomCode}?playerId=...`

Rooms are stored in memory. Restarting the process clears active rooms.

## Checks

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
```

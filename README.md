# gluecksschwein

![CI-Tests](https://github.com/lb28/gluecksschwein/workflows/CI-Tests/badge.svg)

Unity implementation of the Bavarian card game "Schafkopf".

  * Cross-Platform & Multiplayer
  * Built for Windows & Android

## Web Port

The `web-port` branch also contains an experimental web version:

- `web/server`: Python FastAPI backend. It owns all room, player, card, trick, and score state.
- `web/client`: Angular frontend. It renders server state and sends player intents over WebSocket.

### Prerequisites

- Python `>=3.13`
- [`uv`](https://docs.astral.sh/uv/)
- Node.js LTS and npm

The app was verified locally with `uv 0.9.18`, Python `3.14.4`, npm `11.12.1`, and Angular `21`.

### Local Development

Run the backend in one terminal:

```sh
cd web/server
uv sync
uv run uvicorn gluecksschwein_server.main:app --reload
```

The API will be available at `http://localhost:8000`.

Run the frontend in another terminal:

```sh
cd web/client
npm install
npm start
```

Open the Angular dev server URL printed by `npm start`, usually `http://localhost:4200`.
The connection form defaults to `http://localhost:8000`.

### Trying a Game Locally

1. Open the client in one browser tab and create a room.
2. Open three more tabs or browser profiles and join with the displayed room code.
3. In the first tab, click `Start next round`.
4. Use the pre-round controls in turn, then play cards when it is your turn.

Room code and player ID are cached in browser storage for best-effort reconnects. Use `Leave locally` to clear the local browser state.

### Quality Checks

Backend:

```sh
cd web/server
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
```

Frontend:

```sh
cd web/client
npm run build
npm run e2e
npm audit --omit=dev
```

If Playwright browsers are not installed on the machine yet, run:

```sh
cd web/client
npx playwright install
```

### Notes

- State is in-memory only. Restarting the backend clears all rooms.
- There is no account auth or persistent storage in this version.
- Production npm dependencies audit clean with `npm audit --omit=dev`; the full npm audit may include Angular dev-tooling advisories.
- Web CI is not wired yet; planned CI and broader e2e coverage are tracked in `future_work.md`.

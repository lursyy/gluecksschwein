# Gluecksschwein Client

Angular frontend for the web port. It renders server-owned room state and sends player intents over WebSocket.

## Prerequisites

- Node.js LTS
- npm
- Backend running at `http://localhost:8000`

## Local Development

```sh
npm install
npm start
```

Open the dev server URL printed by Angular, usually `http://localhost:4200`.

The connection form defaults to `http://localhost:8000`. Change that field if the backend is running somewhere else.

## Trying a Room

1. Create a room in the first tab.
2. Join the displayed room code from three more tabs or browser profiles.
3. Start the round from the first tab.
4. Follow the turn indicator for pre-round choices and card play.

The browser stores room code, player ID, and server URL in `localStorage` for reconnects.

## Checks

```sh
npm run build
npm audit --omit=dev
```

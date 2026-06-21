from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from starlette import status
from starlette.middleware.cors import CORSMiddleware

from .room import CommandResult, Room, RoomError, RoomManager
from .rules import Card, Rank, RoundMode, Suit

app = FastAPI(title="Gluecksschwein Server")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
)
rooms = RoomManager()


class CreateRoomRequest(BaseModel):
    display_name: str = Field(default="Player 1", alias="displayName")


class CreateRoomResponse(BaseModel):
    room_code: str = Field(alias="roomCode")
    player_id: str = Field(alias="playerId")


class JoinRoomRequest(BaseModel):
    display_name: str = Field(alias="displayName")


class JoinRoomResponse(BaseModel):
    player_id: str = Field(alias="playerId")


class HealthResponse(BaseModel):
    status: str


class WebSocketHub:
    def __init__(self) -> None:
        self._connections: dict[str, dict[str, WebSocket]] = {}

    async def connect(self, room: Room, player_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.setdefault(room.room_code, {})[player_id] = websocket
        rooms.set_connected(room, player_id, True)
        await self.send_room_state(room)

    async def disconnect(self, room: Room, player_id: str) -> None:
        self._connections.get(room.room_code, {}).pop(player_id, None)
        rooms.set_connected(room, player_id, False)
        await self.broadcast(room, "player_left", {"playerId": player_id})
        await self.send_room_state(room)

    async def broadcast(self, room: Room, event_type: str, payload: dict[str, Any]) -> None:
        for websocket in list(self._connections.get(room.room_code, {}).values()):
            await websocket.send_json({"type": event_type, **payload})

    async def send_room_state(self, room: Room) -> None:
        state = rooms.public_state(room)
        for player_id, websocket in list(self._connections.get(room.room_code, {}).items()):
            await websocket.send_json({"type": "room_state", "state": state})
            await websocket.send_json(
                {"type": "private_hand", "cards": rooms.private_hand(room, player_id)}
            )

    async def reject(self, websocket: WebSocket, code: str, message: str) -> None:
        await websocket.send_json({"type": "action_rejected", "code": code, "message": message})


hub = WebSocketHub()


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/rooms")
def create_room(request: CreateRoomRequest | None = None) -> CreateRoomResponse:
    room, player = rooms.create_room(request.display_name if request else "Player 1")
    return CreateRoomResponse(roomCode=room.room_code, playerId=player.player_id)


@app.post("/rooms/{room_code}/join")
def join_room(room_code: str, request: JoinRoomRequest) -> JoinRoomResponse:
    try:
        _room, player = rooms.join_room(room_code, request.display_name)
    except RoomError as exc:
        raise _http_error(exc) from exc
    return JoinRoomResponse(playerId=player.player_id)


@app.get("/rooms/{room_code}")
def get_room(room_code: str) -> dict[str, object]:
    try:
        room = rooms.get_room(room_code)
    except RoomError as exc:
        raise _http_error(exc) from exc
    return rooms.public_state(room)


@app.websocket("/ws/rooms/{room_code}")
async def room_socket(websocket: WebSocket, room_code: str, playerId: str) -> None:  # noqa: N803
    try:
        room = rooms.get_room(room_code)
        rooms.get_player(room, playerId)
    except RoomError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await hub.connect(room, playerId, websocket)
    await hub.broadcast(room, "player_joined", {"playerId": playerId})
    try:
        while True:
            message = await websocket.receive_json()
            await _handle_ws_command(websocket, room, playerId, message)
    except WebSocketDisconnect:
        await hub.disconnect(room, playerId)


async def _handle_ws_command(
    websocket: WebSocket, room: Room, player_id: str, message: dict[str, Any]
) -> None:
    try:
        result = _apply_command(room, player_id, message)
    except (KeyError, TypeError, ValueError) as exc:
        await hub.reject(websocket, "invalid_message", str(exc))
        return
    except RoomError as exc:
        await hub.reject(websocket, exc.code, exc.message)
        return

    for event_type in result.events:
        if event_type == "room_state":
            await hub.send_room_state(room)
        elif event_type == "trick_completed":
            await hub.broadcast(room, "trick_completed", {"completed": result.completed})
        elif event_type == "round_completed":
            await hub.broadcast(room, "round_completed", {"scoreBoard": room.score_board})


def _apply_command(room: Room, player_id: str, message: dict[str, Any]) -> CommandResult:
    command_type = message["type"]
    match command_type:
        case "set_player_name":
            return rooms.set_player_name(room, player_id, str(message["displayName"]))
        case "set_ready":
            return rooms.set_ready(room, player_id, bool(message["ready"]))
        case "start_next_round":
            return rooms.start_next_round(room, player_id)
        case "choose_round_mode":
            mode = RoundMode(str(message["roundMode"]))
            suit = Suit(str(message["roundSuit"])) if message.get("roundSuit") else None
            return rooms.choose_round_mode(room, player_id, mode, suit)
        case "play_card":
            card_payload = message["card"]
            card = Card(Suit(str(card_payload["suit"])), Rank(str(card_payload["rank"])))
            return rooms.play_card(room, player_id, card)
    raise ValueError(f"Unknown command type: {command_type}")


def _http_error(exc: RoomError) -> HTTPException:
    status_code = (
        status.HTTP_404_NOT_FOUND if exc.code == "room_not_found" else status.HTTP_400_BAD_REQUEST
    )
    return HTTPException(status_code=status_code, detail={"code": exc.code, "message": exc.message})

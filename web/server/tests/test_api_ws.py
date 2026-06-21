from typing import Any

from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from gluecksschwein_server.main import app


def receive_until(ws: WebSocketTestSession, message_type: str) -> dict[str, Any]:
    for _ in range(10):
        message = ws.receive_json()
        if message.get("type") == message_type:
            return message
    raise AssertionError(f"Did not receive {message_type}")


def receive_private_hand_with_cards(ws: WebSocketTestSession) -> dict[str, Any]:
    for _ in range(20):
        message = ws.receive_json()
        if message.get("type") == "private_hand" and len(message["cards"]) == 8:
            return message
    raise AssertionError("Did not receive a dealt private hand")


def receive_state_phase(ws: WebSocketTestSession, phase: str) -> dict[str, Any]:
    for _ in range(20):
        message = ws.receive_json()
        if message.get("type") == "room_state" and message["state"]["phase"] == phase:
            return message
    raise AssertionError(f"Did not receive room_state phase {phase}")


def create_full_room(client: TestClient) -> tuple[str, list[str]]:
    response = client.post("/rooms", json={"displayName": "Host"})
    body = response.json()
    room_code = body["roomCode"]
    player_ids = [body["playerId"]]
    for index in range(3):
        join = client.post(f"/rooms/{room_code}/join", json={"displayName": f"Player {index + 2}"})
        player_ids.append(join.json()["playerId"])
    return room_code, player_ids


def test_rest_health_and_room_lifecycle() -> None:
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}

        room_code, player_ids = create_full_room(client)
        summary = client.get(f"/rooms/{room_code}").json()

        assert summary["roomCode"] == room_code
        assert summary["phase"] == "ready"
        assert [player["playerId"] for player in summary["players"]] == player_ids
        assert "hand" not in summary["players"][0]


def test_rooms_post_cors_preflight() -> None:
    with TestClient(app) as client:
        response = client.options(
            "/rooms",
            headers={
                "Origin": "http://localhost:4200",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://localhost:4200"
        assert "POST" in response.headers["access-control-allow-methods"]


def test_websocket_broadcasts_state_and_private_hands_only_to_owner() -> None:
    with TestClient(app) as client:
        room_code, player_ids = create_full_room(client)
        with (
            client.websocket_connect(f"/ws/rooms/{room_code}?playerId={player_ids[0]}") as host_ws,
            client.websocket_connect(
                f"/ws/rooms/{room_code}?playerId={player_ids[1]}"
            ) as second_ws,
        ):
            receive_until(host_ws, "private_hand")
            receive_until(second_ws, "private_hand")

            host_ws.send_json({"type": "start_next_round"})
            host_state = receive_state_phase(host_ws, "pre_round")
            second_state = receive_state_phase(second_ws, "pre_round")
            host_hand = receive_private_hand_with_cards(host_ws)
            second_hand = receive_private_hand_with_cards(second_ws)

            assert host_state["state"]["phase"] == "pre_round"
            assert second_state["state"]["phase"] == "pre_round"
            assert len(host_hand["cards"]) == 8
            assert len(second_hand["cards"]) == 8
            assert host_hand["cards"] != second_hand["cards"]
            assert "cards" not in host_state["state"]["players"][0]

            second_ws.send_json(
                {
                    "type": "play_card",
                    "card": second_hand["cards"][0],
                }
            )
            rejection = receive_until(second_ws, "action_rejected")
            assert rejection["code"] in {"wrong_phase", "not_current_turn"}


def test_websocket_rejects_unknown_room() -> None:
    with TestClient(app) as client:
        try:
            with client.websocket_connect("/ws/rooms/NOPE1?playerId=missing"):
                pass
        except Exception as exc:
            assert exc is not None
        else:
            raise AssertionError("Expected websocket connection to fail")

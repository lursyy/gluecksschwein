from gluecksschwein_server.room import Phase, RoomError, RoomManager
from gluecksschwein_server.rules import Card, RoundMode, Suit, is_legal_play


def make_started_room() -> tuple[RoomManager, str, list[str]]:
    manager = RoomManager()
    room, host = manager.create_room("Host")
    player_ids = [host.player_id]
    for index in range(3):
        _room, player = manager.join_room(room.room_code, f"Player {index + 2}")
        player_ids.append(player.player_id)
    manager.start_next_round(room, host.player_id)
    return manager, room.room_code, player_ids


def test_room_creation_and_join_summary() -> None:
    manager = RoomManager()
    room, host = manager.create_room("Luis")

    assert room.phase == Phase.WAITING
    assert host.seat == 0

    for index in range(3):
        manager.join_room(room.room_code, f"Player {index}")

    state = manager.public_state(room)
    assert state["phase"] == Phase.READY
    assert len(state["players"]) == 4
    assert "hand" not in state["players"][0]


def test_pre_round_resolves_after_four_passes() -> None:
    manager, room_code, player_ids = make_started_room()
    room = manager.get_room(room_code)

    assert room.phase == Phase.PRE_ROUND
    assert room.current_turn_player_id == player_ids[0]
    for player_id in player_ids:
        manager.choose_round_mode(room, player_id, RoundMode.RAMSCH)

    assert room.phase == Phase.ROUND
    assert room.round_mode == RoundMode.RAMSCH
    assert room.current_turn_player_id == player_ids[0]
    assert room.round_groups == [[player_id] for player_id in player_ids]


def test_pre_round_rejects_weaker_choice() -> None:
    manager, room_code, player_ids = make_started_room()
    room = manager.get_room(room_code)

    manager.choose_round_mode(room, player_ids[0], RoundMode.FARB_SOLO, Suit.BLATT)
    try:
        manager.choose_round_mode(room, player_ids[1], RoundMode.SAUSPIEL, Suit.SCHELLN)
    except RoomError as exc:
        assert exc.code == "choice_too_weak"
    else:
        raise AssertionError("Expected weaker pre-round choice to be rejected")


def test_illegal_play_rejected_without_mutation() -> None:
    manager, room_code, player_ids = make_started_room()
    room = manager.get_room(room_code)
    for player_id in player_ids:
        manager.choose_round_mode(room, player_id, RoundMode.RAMSCH)

    current = manager.get_player(room, player_ids[0])
    next_player = manager.get_player(room, player_ids[1])
    current.hand = [Card.from_code("S7")]
    next_player.hand = [Card.from_code("S8"), Card.from_code("E7")]

    manager.play_card(room, current.player_id, Card.from_code("S7"))
    try:
        manager.play_card(room, next_player.player_id, Card.from_code("E7"))
    except RoomError as exc:
        assert exc.code == "illegal_card"
    else:
        raise AssertionError("Expected off-suit card to be rejected")

    assert next_player.hand == [Card.from_code("S8"), Card.from_code("E7")]
    assert [played.card for played in room.current_trick] == [Card.from_code("S7")]


def test_full_round_updates_scoreboard() -> None:
    manager, room_code, player_ids = make_started_room()
    room = manager.get_room(room_code)
    for player_id in player_ids:
        manager.choose_round_mode(room, player_id, RoundMode.RAMSCH)

    hands = [
        ["S7", "S8", "S9", "SK", "S1", "SA", "SU", "SO"],
        ["H7", "H8", "H9", "HK", "H1", "HA", "HU", "HO"],
        ["B7", "B8", "B9", "BK", "B1", "BA", "BU", "BO"],
        ["E7", "E8", "E9", "EK", "E1", "EA", "EU", "EO"],
    ]
    for player_id, codes in zip(player_ids, hands, strict=True):
        manager.get_player(room, player_id).hand = [Card.from_code(code) for code in codes]

    while room.phase == Phase.ROUND:
        player = manager.get_player(room, room.current_turn_player_id or "")
        card = next(
            card
            for card in player.hand
            if is_legal_play(
                player.hand,
                [played.card for played in room.current_trick],
                card,
                room.round_mode,
                room.round_suit,
            )
        )
        manager.play_card(room, player.player_id, card)

    assert room.phase == Phase.ROUND_FINISHED
    assert len(room.score_board) == 1
    assert sum(room.score_board[0].values()) == 120
    assert all(len(player.hand) == 0 for player in room.players)

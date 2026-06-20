from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from random import SystemRandom
from secrets import token_urlsafe
from typing import Any

from .rules import (
    MODE_STRENGTH,
    Card,
    Rank,
    RoundMode,
    Suit,
    calculate_winning_card,
    deal,
    initialize_deck,
    is_legal_play,
    shuffled_deck,
    trick_worth,
)


class Phase(StrEnum):
    WAITING = "waiting"
    READY = "ready"
    PRE_ROUND = "pre_round"
    ROUND = "round"
    ROUND_FINISHED = "round_finished"


class RoomError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class PlayerState:
    player_id: str
    seat: int
    display_name: str
    ready: bool = False
    connected: bool = False
    hand: list[Card] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PlayedCard:
    player_id: str
    card: Card


@dataclass(frozen=True, slots=True)
class CompletedTrick:
    cards: tuple[PlayedCard, ...]
    winner_player_id: str
    worth: int


@dataclass(slots=True)
class Room:
    room_code: str
    players: list[PlayerState]
    phase: Phase = Phase.WAITING
    current_turn_player_id: str | None = None
    round_starting_player_id: str | None = None
    previous_round_starting_player_id: str | None = None
    round_mode: RoundMode = RoundMode.RAMSCH
    round_suit: Suit = Suit.HERZ
    round_decider_player_id: str | None = None
    pre_round_seen_player_ids: list[str] = field(default_factory=list)
    round_groups: list[list[str]] = field(default_factory=list)
    current_trick: list[PlayedCard] = field(default_factory=list)
    completed_tricks: list[CompletedTrick] = field(default_factory=list)
    score_board: list[dict[str, int]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CommandResult:
    events: tuple[str, ...] = ("room_state",)
    completed: bool = False


class RoomManager:
    def __init__(self) -> None:
        self._rooms: dict[str, Room] = {}
        self._rng = SystemRandom()

    def create_room(self, display_name: str = "Player 1") -> tuple[Room, PlayerState]:
        room_code = self._new_room_code()
        player = PlayerState(
            player_id=self._new_player_id(),
            seat=0,
            display_name=display_name.strip() or "Player 1",
        )
        room = Room(room_code=room_code, players=[player])
        self._rooms[room_code] = room
        return room, player

    def join_room(self, room_code: str, display_name: str) -> tuple[Room, PlayerState]:
        room = self.get_room(room_code)
        if len(room.players) >= 4:
            raise RoomError("room_full", "Room already has 4 players")
        if room.phase not in {Phase.WAITING, Phase.READY}:
            raise RoomError("room_in_progress", "Cannot join a room after play has started")

        seat = len(room.players)
        player = PlayerState(
            player_id=self._new_player_id(),
            seat=seat,
            display_name=display_name.strip() or f"Player {seat + 1}",
        )
        room.players.append(player)
        if len(room.players) == 4:
            room.phase = Phase.READY
        return room, player

    def get_room(self, room_code: str) -> Room:
        room = self._rooms.get(room_code.upper())
        if room is None:
            raise RoomError("room_not_found", "Room does not exist")
        return room

    def get_player(self, room: Room, player_id: str) -> PlayerState:
        player = next(
            (candidate for candidate in room.players if candidate.player_id == player_id),
            None,
        )
        if player is None:
            raise RoomError("not_room_member", "Player is not in this room")
        return player

    def set_connected(self, room: Room, player_id: str, connected: bool) -> None:
        self.get_player(room, player_id).connected = connected

    def set_player_name(self, room: Room, player_id: str, display_name: str) -> CommandResult:
        self.get_player(room, player_id).display_name = display_name.strip() or "Player"
        return CommandResult()

    def set_ready(self, room: Room, player_id: str, ready: bool) -> CommandResult:
        self.get_player(room, player_id).ready = ready
        if len(room.players) == 4 and room.phase == Phase.WAITING:
            room.phase = Phase.READY
        return CommandResult()

    def start_next_round(self, room: Room, player_id: str) -> CommandResult:
        player = self.get_player(room, player_id)
        if player.seat != 0:
            raise RoomError("not_host", "Only the room creator can start the next round")
        if len(room.players) != 4:
            raise RoomError("not_enough_players", "A round needs exactly 4 players")
        if room.phase not in {Phase.READY, Phase.ROUND_FINISHED}:
            raise RoomError("wrong_phase", "Cannot start a round from the current phase")

        self._enter_pre_round(room)
        return CommandResult()

    def choose_round_mode(
        self,
        room: Room,
        player_id: str,
        round_mode: RoundMode,
        round_suit: Suit | None = None,
    ) -> CommandResult:
        self.get_player(room, player_id)
        if room.phase != Phase.PRE_ROUND:
            raise RoomError("wrong_phase", "Round mode can only be chosen before a round")
        if room.current_turn_player_id != player_id:
            raise RoomError("not_current_turn", "It is not this player's turn")
        if player_id in room.pre_round_seen_player_ids:
            raise RoomError("already_chosen", "Player already chose for this pre-round")

        self._validate_round_choice(room, round_mode, round_suit)
        room.pre_round_seen_player_ids.append(player_id)

        if round_mode != RoundMode.RAMSCH:
            room.round_mode = round_mode
            room.round_suit = round_suit or Suit.HERZ
            room.round_decider_player_id = player_id

        next_player_id = self._next_player_id(room, player_id)
        pre_round_finished = (
            round_mode in {RoundMode.FARB_WENZ, RoundMode.WENZ}
            or next_player_id == room.round_starting_player_id
        )
        if pre_round_finished:
            self._enter_round(room)
        else:
            room.current_turn_player_id = next_player_id
        return CommandResult()

    def play_card(self, room: Room, player_id: str, card: Card) -> CommandResult:
        player = self.get_player(room, player_id)
        if room.phase != Phase.ROUND:
            raise RoomError("wrong_phase", "Cards can only be played during a round")
        if room.current_turn_player_id != player_id:
            raise RoomError("not_current_turn", "It is not this player's turn")
        trick_cards = [played.card for played in room.current_trick]
        if not is_legal_play(player.hand, trick_cards, card, room.round_mode, room.round_suit):
            raise RoomError("illegal_card", "That card cannot be played now")

        player.hand.remove(card)
        room.current_trick.append(PlayedCard(player_id=player_id, card=card))

        if len(room.current_trick) < 4:
            room.current_turn_player_id = self._next_player_id(room, player_id)
            return CommandResult()

        winning_card = calculate_winning_card(
            trick_cards + [card], room.round_mode, room.round_suit
        )
        winner_index = next(
            index
            for index, played_card in enumerate(room.current_trick)
            if played_card.card == winning_card
        )
        winner_player_id = room.current_trick[winner_index].player_id
        room.completed_tricks.append(
            CompletedTrick(
                cards=tuple(room.current_trick),
                winner_player_id=winner_player_id,
                worth=trick_worth(played.card for played in room.current_trick),
            )
        )
        room.current_trick.clear()
        room.current_turn_player_id = winner_player_id

        if len(room.completed_tricks) == 8:
            self._finish_round(room)
            return CommandResult(
                events=("trick_completed", "round_completed", "room_state"),
                completed=True,
            )
        return CommandResult(events=("trick_completed", "room_state"), completed=True)

    def public_state(self, room: Room) -> dict[str, Any]:
        return {
            "roomCode": room.room_code,
            "phase": room.phase,
            "players": [
                {
                    "playerId": player.player_id,
                    "seat": player.seat,
                    "displayName": player.display_name,
                    "ready": player.ready,
                    "connected": player.connected,
                    "handCount": len(player.hand),
                }
                for player in room.players
            ],
            "currentTurnPlayerId": room.current_turn_player_id,
            "roundStartingPlayerId": room.round_starting_player_id,
            "roundMode": room.round_mode,
            "roundSuit": room.round_suit,
            "roundDeciderPlayerId": room.round_decider_player_id,
            "roundGroups": room.round_groups,
            "currentTrick": [
                {"playerId": played.player_id, "card": self.card_payload(played.card)}
                for played in room.current_trick
            ],
            "completedTrickCount": len(room.completed_tricks),
            "scoreBoard": room.score_board,
        }

    def private_hand(self, room: Room, player_id: str) -> list[dict[str, str]]:
        return [self.card_payload(card) for card in self.get_player(room, player_id).hand]

    @staticmethod
    def card_payload(card: Card) -> dict[str, str]:
        return {"suit": card.suit, "rank": card.rank, "code": card.code}

    def _enter_pre_round(self, room: Room) -> None:
        previous_starter = room.previous_round_starting_player_id
        if previous_starter is None or previous_starter not in {
            player.player_id for player in room.players
        }:
            previous_starter = room.players[-1].player_id
        starter_id = self._next_player_id(room, previous_starter)

        hands = deal(shuffled_deck(self._rng))
        for player, hand in zip(room.players, hands, strict=True):
            player.hand = hand
            player.ready = False

        room.phase = Phase.PRE_ROUND
        room.current_turn_player_id = starter_id
        room.round_starting_player_id = starter_id
        room.previous_round_starting_player_id = starter_id
        room.round_mode = RoundMode.RAMSCH
        room.round_suit = Suit.HERZ
        room.round_decider_player_id = None
        room.pre_round_seen_player_ids.clear()
        room.round_groups.clear()
        room.current_trick.clear()
        room.completed_tricks.clear()

    def _enter_round(self, room: Room) -> None:
        room.phase = Phase.ROUND
        room.current_turn_player_id = room.round_starting_player_id
        room.round_groups = self._calculate_round_groups(room)
        room.current_trick.clear()
        room.completed_tricks.clear()

    def _finish_round(self, room: Room) -> None:
        room.score_board.append(self._calculate_round_scores(room))
        for player in room.players:
            player.hand.clear()
        room.phase = Phase.ROUND_FINISHED
        room.current_turn_player_id = None

    def _calculate_round_scores(self, room: Room) -> dict[str, int]:
        groups = room.round_groups
        scores = {player.player_id: 0 for player in room.players}
        for trick in room.completed_tricks:
            winner_group = next(group for group in groups if trick.winner_player_id in group)
            for player_id in winner_group:
                scores[player_id] += trick.worth
        return scores

    def _calculate_round_groups(self, room: Room) -> list[list[str]]:
        player_ids = [player.player_id for player in room.players]
        if room.round_mode == RoundMode.RAMSCH:
            return [[player_id] for player_id in player_ids]

        if room.round_decider_player_id is None:
            raise RoomError("missing_decider", "Round mode needs a deciding player")

        if room.round_mode == RoundMode.SAUSPIEL:
            sau = Card(room.round_suit, Rank.ASS)
            owner = next((player.player_id for player in room.players if sau in player.hand), None)
            if owner is None:
                raise RoomError("missing_sau", "No player owns the sought ace")
            group = list(dict.fromkeys([owner, room.round_decider_player_id]))
            group_set = set(group)
            return [group, [player_id for player_id in player_ids if player_id not in group_set]]

        group = [room.round_decider_player_id]
        group_set = set(group)
        return [group, [player_id for player_id in player_ids if player_id not in group_set]]

    def _validate_round_choice(
        self, room: Room, round_mode: RoundMode, round_suit: Suit | None
    ) -> None:
        if round_mode == RoundMode.RAMSCH:
            return
        if MODE_STRENGTH[round_mode] <= MODE_STRENGTH[room.round_mode]:
            raise RoomError("choice_too_weak", "Choice must beat the current round mode")
        if round_mode in {RoundMode.SAUSPIEL, RoundMode.FARB_SOLO, RoundMode.FARB_WENZ}:
            if round_suit is None:
                raise RoomError("missing_suit", "This round mode requires a suit")
        elif round_suit is not None:
            raise RoomError("unexpected_suit", "Wenz does not use a chosen suit")

    def _next_player_id(self, room: Room, player_id: str) -> str:
        index = next(
            (candidate.seat for candidate in room.players if candidate.player_id == player_id),
            -1,
        )
        if index == -1:
            raise RoomError("not_room_member", "Player is not in this room")
        return room.players[(index + 1) % len(room.players)].player_id

    def _new_room_code(self) -> str:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        while True:
            code = "".join(self._rng.choice(alphabet) for _ in range(5))
            if code not in self._rooms:
                return code

    @staticmethod
    def _new_player_id() -> str:
        return token_urlsafe(12)


def demo_room_with_dealt_cards() -> Room:
    players = [
        PlayerState(player_id=f"p{index}", seat=index, display_name=f"Player {index + 1}")
        for index in range(4)
    ]
    hands = deal(initialize_deck())
    for player, hand in zip(players, hands, strict=True):
        player.hand = hand
    return Room(room_code="DEMO1", players=players, phase=Phase.ROUND)

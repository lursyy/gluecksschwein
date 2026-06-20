from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from random import Random


class Suit(StrEnum):
    SCHELLN = "schelln"
    HERZ = "herz"
    BLATT = "blatt"
    EICHEL = "eichel"


class Rank(StrEnum):
    SIEBEN = "7"
    ACHT = "8"
    NEUN = "9"
    UNTER = "unter"
    OBER = "ober"
    KOENIG = "koenig"
    ZEHN = "10"
    ASS = "ass"


class RoundMode(StrEnum):
    RAMSCH = "ramsch"
    SAUSPIEL = "sauspiel"
    FARB_SOLO = "farb_solo"
    FARB_WENZ = "farb_wenz"
    WENZ = "wenz"


SUIT_ORDER: tuple[Suit, ...] = (Suit.SCHELLN, Suit.HERZ, Suit.BLATT, Suit.EICHEL)
RANK_ORDER: tuple[Rank, ...] = (
    Rank.SIEBEN,
    Rank.ACHT,
    Rank.NEUN,
    Rank.UNTER,
    Rank.OBER,
    Rank.KOENIG,
    Rank.ZEHN,
    Rank.ASS,
)
MODE_STRENGTH: dict[RoundMode, int] = {
    RoundMode.RAMSCH: 0,
    RoundMode.SAUSPIEL: 1,
    RoundMode.FARB_SOLO: 2,
    RoundMode.FARB_WENZ: 3,
    RoundMode.WENZ: 4,
}
RANK_WORTH: dict[Rank, int] = {
    Rank.SIEBEN: 0,
    Rank.ACHT: 0,
    Rank.NEUN: 0,
    Rank.UNTER: 2,
    Rank.OBER: 3,
    Rank.KOENIG: 4,
    Rank.ZEHN: 10,
    Rank.ASS: 11,
}


@dataclass(frozen=True, slots=True, order=True)
class Card:
    suit: Suit
    rank: Rank

    @classmethod
    def from_code(cls, code: str) -> Card:
        if len(code) != 2:
            raise ValueError("Card code must have exactly 2 characters")
        return cls(_suit_from_code(code[0]), _rank_from_code(code[1]))

    @property
    def code(self) -> str:
        return f"{_suit_to_code(self.suit)}{_rank_to_code(self.rank)}"

    @property
    def worth(self) -> int:
        return RANK_WORTH[self.rank]


def initialize_deck() -> list[Card]:
    return [Card(suit, rank) for suit in SUIT_ORDER for rank in RANK_ORDER]


def shuffled_deck(rng: Random | None = None) -> list[Card]:
    deck = initialize_deck()
    (rng or Random()).shuffle(deck)
    return deck


def deal(deck: list[Card], player_count: int = 4, cards_per_player: int = 8) -> list[list[Card]]:
    expected_count = player_count * cards_per_player
    if len(deck) != expected_count:
        raise ValueError(f"Expected {expected_count} cards, got {len(deck)}")
    return [
        deck[index : index + cards_per_player]
        for index in range(0, expected_count, cards_per_player)
    ]


def get_trump_list(round_mode: RoundMode, round_suit: Suit) -> list[Card]:
    trumps = [Card(suit, Rank.UNTER) for suit in SUIT_ORDER]
    if round_mode == RoundMode.WENZ:
        return trumps

    additional_trump_suit = (
        round_suit if round_mode in {RoundMode.FARB_SOLO, RoundMode.FARB_WENZ} else Suit.HERZ
    )
    suit_trumps = [
        Card(additional_trump_suit, rank)
        for rank in RANK_ORDER
        if rank != Rank.UNTER and (rank != Rank.OBER or round_mode == RoundMode.FARB_WENZ)
    ]
    trumps = [*suit_trumps, *trumps]

    if round_mode == RoundMode.FARB_WENZ:
        return trumps

    return [*trumps, *(Card(suit, Rank.OBER) for suit in SUIT_ORDER)]


def calculate_winning_card(cards: Iterable[Card], round_mode: RoundMode, round_suit: Suit) -> Card:
    card_list = list(cards)
    if not card_list:
        raise ValueError("Cannot calculate a winner for an empty trick")

    trumps = get_trump_list(round_mode, round_suit)
    winner = card_list[0]
    for card in card_list[1:]:
        winner = compare_cards(winner, card, trumps)
    return winner


def compare_cards(current_winner: Card, challenger: Card, trumps: list[Card]) -> Card:
    winner_precedence = _trump_precedence(current_winner, trumps)
    challenger_precedence = _trump_precedence(challenger, trumps)

    if winner_precedence == -1 and challenger_precedence == -1:
        if challenger.suit == current_winner.suit and _rank_value(challenger.rank) > _rank_value(
            current_winner.rank
        ):
            return challenger
        return current_winner

    if winner_precedence == challenger_precedence:
        raise ValueError("Duplicate card precedence detected")
    return current_winner if winner_precedence > challenger_precedence else challenger


def is_trump(card: Card, round_mode: RoundMode, round_suit: Suit) -> bool:
    return card in get_trump_list(round_mode, round_suit)


def is_legal_play(
    hand: list[Card],
    trick_cards: list[Card],
    card: Card,
    round_mode: RoundMode,
    round_suit: Suit,
) -> bool:
    if card not in hand:
        return False
    if not trick_cards:
        return True

    lead = trick_cards[0]
    lead_is_trump = is_trump(lead, round_mode, round_suit)
    if lead_is_trump:
        has_trump = any(is_trump(hand_card, round_mode, round_suit) for hand_card in hand)
        return not has_trump or is_trump(card, round_mode, round_suit)

    has_lead_suit = any(
        hand_card.suit == lead.suit and not is_trump(hand_card, round_mode, round_suit)
        for hand_card in hand
    )
    return not has_lead_suit or (
        card.suit == lead.suit and not is_trump(card, round_mode, round_suit)
    )


def trick_worth(cards: Iterable[Card]) -> int:
    return sum(card.worth for card in cards)


def _trump_precedence(card: Card, trumps: list[Card]) -> int:
    try:
        return trumps.index(card)
    except ValueError:
        return -1


def _rank_value(rank: Rank) -> int:
    return RANK_ORDER.index(rank)


def _suit_from_code(char: str) -> Suit:
    match char:
        case "S":
            return Suit.SCHELLN
        case "H":
            return Suit.HERZ
        case "B":
            return Suit.BLATT
        case "E":
            return Suit.EICHEL
    raise ValueError("Suit must be one of S, H, B, E")


def _rank_from_code(char: str) -> Rank:
    match char:
        case "7":
            return Rank.SIEBEN
        case "8":
            return Rank.ACHT
        case "9":
            return Rank.NEUN
        case "1":
            return Rank.ZEHN
        case "U":
            return Rank.UNTER
        case "O":
            return Rank.OBER
        case "K":
            return Rank.KOENIG
        case "A":
            return Rank.ASS
    raise ValueError("Rank must be one of 7, 8, 9, 1, U, O, K, A")


def _suit_to_code(suit: Suit) -> str:
    return {
        Suit.SCHELLN: "S",
        Suit.HERZ: "H",
        Suit.BLATT: "B",
        Suit.EICHEL: "E",
    }[suit]


def _rank_to_code(rank: Rank) -> str:
    return {
        Rank.SIEBEN: "7",
        Rank.ACHT: "8",
        Rank.NEUN: "9",
        Rank.ZEHN: "1",
        Rank.UNTER: "U",
        Rank.OBER: "O",
        Rank.KOENIG: "K",
        Rank.ASS: "A",
    }[rank]

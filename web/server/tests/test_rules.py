from gluecksschwein_server.rules import (
    Card,
    Rank,
    RoundMode,
    Suit,
    calculate_winning_card,
    get_trump_list,
    initialize_deck,
)


def cards(codes: list[str]) -> list[Card]:
    return [Card.from_code(code) for code in codes]


def assert_incremental_winners(
    trick: list[str], expected: list[str], mode: RoundMode, suit: Suit = Suit.HERZ
) -> None:
    card_list = cards(trick)
    for size, expected_code in zip(range(2, 5), expected, strict=True):
        assert calculate_winning_card(card_list[:size], mode, suit) == Card.from_code(expected_code)


def test_total_card_worth() -> None:
    assert sum(card.worth for card in initialize_deck()) == 120


def test_trump_list_sauspiel() -> None:
    expected = cards(
        ["H7", "H8", "H9", "HK", "H1", "HA", "SU", "HU", "BU", "EU", "SO", "HO", "BO", "EO"]
    )

    assert get_trump_list(RoundMode.SAUSPIEL, Suit.HERZ) == expected
    assert get_trump_list(RoundMode.SAUSPIEL, Suit.SCHELLN) == expected
    assert get_trump_list(RoundMode.SAUSPIEL, Suit.EICHEL) == expected


def test_trump_list_solo() -> None:
    herz_expected = cards(
        ["H7", "H8", "H9", "HK", "H1", "HA", "SU", "HU", "BU", "EU", "SO", "HO", "BO", "EO"]
    )
    schelln_expected = cards(
        ["S7", "S8", "S9", "SK", "S1", "SA", "SU", "HU", "BU", "EU", "SO", "HO", "BO", "EO"]
    )

    assert get_trump_list(RoundMode.FARB_SOLO, Suit.HERZ) == herz_expected
    assert get_trump_list(RoundMode.FARB_SOLO, Suit.EICHEL) != herz_expected
    assert get_trump_list(RoundMode.FARB_SOLO, Suit.BLATT) != herz_expected
    assert get_trump_list(RoundMode.FARB_SOLO, Suit.SCHELLN) == schelln_expected


def test_trump_list_wenz_and_farb_wenz() -> None:
    assert get_trump_list(RoundMode.WENZ, Suit.HERZ) == cards(["SU", "HU", "BU", "EU"])
    assert get_trump_list(RoundMode.WENZ, Suit.SCHELLN) == cards(["SU", "HU", "BU", "EU"])
    assert get_trump_list(RoundMode.FARB_WENZ, Suit.BLATT) == cards(
        ["B7", "B8", "B9", "BO", "BK", "B1", "BA", "SU", "HU", "BU", "EU"]
    )


def test_sauspiel_trick_winners() -> None:
    scenarios = [
        (["EK", "B1", "HA", "SU"], ["EK", "HA", "SU"]),
        (["S7", "B1", "H9", "EO"], ["S7", "H9", "EO"]),
        (["B9", "B8", "SA", "EK"], ["B9", "B9", "B9"]),
        (["B9", "B1", "SA", "EK"], ["B1", "B1", "B1"]),
        (["EA", "EK", "EU", "BA"], ["EA", "EU", "EU"]),
        (["H7", "SU", "B1", "H9"], ["SU", "SU", "SU"]),
        (["H7", "SU", "EO", "H9"], ["SU", "EO", "EO"]),
        (["B8", "B9", "B1", "BK"], ["B9", "B1", "B1"]),
    ]
    for trick, expected in scenarios:
        assert_incremental_winners(trick, expected, RoundMode.SAUSPIEL)


def test_solo_trick_winners() -> None:
    scenarios = [
        (["S7", "B1", "H9", "EO"], ["B1", "B1", "EO"], Suit.BLATT),
        (["B9", "B8", "SA", "EK"], ["B9", "B9", "B9"], Suit.BLATT),
        (["B9", "B8", "SA", "EK"], ["B9", "B9", "EK"], Suit.EICHEL),
        (["E9", "EU", "EA", "BA"], ["EU", "EU", "EU"], Suit.EICHEL),
        (["B9", "B1", "SA", "EK"], ["B1", "SA", "SA"], Suit.SCHELLN),
        (["H7", "B1", "H9", "SU"], ["H7", "H9", "SU"], Suit.SCHELLN),
        (["E7", "B1", "H9", "SU"], ["E7", "E7", "SU"], Suit.SCHELLN),
    ]
    for trick, expected, suit in scenarios:
        assert_incremental_winners(trick, expected, RoundMode.FARB_SOLO, suit)


def test_wenz_trick_winners() -> None:
    scenarios = [
        (["S7", "B1", "H9", "EO"], ["S7", "S7", "S7"]),
        (["B1", "BK", "SO", "HU"], ["B1", "B1", "HU"]),
        (["B9", "B1", "SA", "EK"], ["B1", "B1", "B1"]),
        (["EA", "EK", "EU", "HO"], ["EA", "EU", "EU"]),
        (["S9", "H1", "SO", "SK"], ["S9", "SO", "SK"]),
        (["S9", "SK", "SO", "S1"], ["SK", "SK", "S1"]),
        (["S9", "SA", "SO", "S1"], ["SA", "SA", "SA"]),
        (["S9", "EO", "SO", "S1"], ["S9", "SO", "S1"]),
    ]
    for trick, expected in scenarios:
        assert_incremental_winners(trick, expected, RoundMode.WENZ)


def test_card_codes_round_trip() -> None:
    assert Card(Suit.EICHEL, Rank.OBER).code == "EO"
    assert Card.from_code("H1") == Card(Suit.HERZ, Rank.ZEHN)

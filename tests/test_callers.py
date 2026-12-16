import pytest

from conch_phone.callers import identify, player_key


def test_a_visible_number_is_the_callers_identity():
    assert identify(" +12025550123 ").number == "+12025550123"


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "anonymous",
        "client:judge",
        "sip:a@b.c",
        "+266696687",
        "+7378742833",
        "+8656696",
        "+86282452253",
        "+2562533",
    ],
)
def test_hidden_numbers_are_guests_and_never_share_an_identity(raw):
    assert identify(raw).is_guest


def test_a_player_key_is_stable_secret_and_hides_the_number():
    key = player_key("+12025550123", "s")
    assert key == player_key("+12025550123", "s")
    assert key != player_key("+12025550123", "other")
    assert "2025550123" not in key

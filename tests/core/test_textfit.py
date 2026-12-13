import pytest

from custom_components.buttonplus.core.textfit import aligned, text_width


def test_width_grows_with_the_text_and_the_font_size() -> None:
    assert text_width("", 3) == 0
    assert text_width("88", 3) == pytest.approx(2 * text_width("8", 3))
    assert text_width("8", 4) > text_width("8", 3)
    assert text_width("1", 3) < text_width("8", 3) < text_width("W", 3)


def test_left_text_is_unchanged() -> None:
    assert aligned("21.5", "Kitchen", "°C", width=100, fontsize=3, align="left") == "21.5"


def test_centred_text_gets_half_the_free_room_as_spaces() -> None:
    value = aligned("07:05", "", "", width=100, fontsize=5, align="center")
    assert value.lstrip(" ") == "07:05"
    padding = text_width(value[: len(value) - 5], 5)
    free = 100 - text_width("07:05", 5)
    assert padding == pytest.approx(free / 2, abs=text_width(" ", 5) / 2)


def test_right_text_gets_all_the_free_room_as_spaces() -> None:
    value = aligned("12", "", "", width=50, fontsize=3, align="right")
    padding = text_width(value[:-2], 3)
    assert 0 <= 50 - text_width("12", 3) - padding < text_width(" ", 3)
    assert text_width(value, 3) <= 50


def test_the_unit_takes_room_on_the_same_line() -> None:
    bare = aligned("21.5", "", "", width=100, fontsize=2, align="center")
    with_unit = aligned("21.5", "", "°C", width=100, fontsize=2, align="center")
    assert len(with_unit) < len(bare)


def test_labelled_text_is_unchanged() -> None:
    assert aligned("21.5", "Kitchen", "", width=100, fontsize=2, align="center") == "21.5"


def test_text_wider_than_its_box_is_unchanged() -> None:
    assert aligned("12:34:56", "", "", width=20, fontsize=5, align="center") == "12:34:56"


def test_empty_text_stays_empty() -> None:
    assert aligned("", "", "", width=100, fontsize=3, align="center") == ""


@pytest.mark.parametrize(
    ("text", "fontsize", "measured"),
    [
        ("11:24", 1, 9.5),
        ("10° ↓1 ↑22", 2, 28.0),
        ("10° ↓1 ↑22", 3, 43.3),
        ("795.0", 4, 38.4),
        ("2.0", 5, 30.6),
    ],
)
def test_widths_match_the_device(text: str, fontsize: int, measured: float) -> None:
    """Widths in % of the screen, measured on photos of a firmware 3.1.9 device."""
    assert text_width(text, fontsize) == pytest.approx(measured, abs=1.5)


def test_a_space_is_about_half_a_digit() -> None:
    """Measured on the device: "8", ten spaces, "8" puts the second 8 about 6 digits along."""
    assert text_width(" " * 10, 1) / text_width("8", 1) == pytest.approx(5.1, abs=0.3)


def test_sizes_above_5_grow_like_size_5() -> None:
    assert text_width("8", 10) == pytest.approx(2 * text_width("8", 5))
    assert aligned("8", "", "", width=100, fontsize=6, align="center").endswith("8")

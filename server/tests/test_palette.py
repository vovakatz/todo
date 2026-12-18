import colorsys

from app.palette import COLUMN_COLORS, next_column_color

TEAL, LAVENDER, SAGE, SKY, PINK = "#93d2ca", "#c9b8ef", "#bcdba3", "#a9cff0", "#f2b8d4"


def hsl_hue_saturation(hex_: str) -> tuple[float, float]:
    r, g, b = (int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, _l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, s


def test_palette_order():
    assert COLUMN_COLORS == (TEAL, LAVENDER, SAGE, SKY, PINK)


def test_first_unused_in_palette_order():
    assert next_column_color([]) == TEAL
    assert next_column_color([TEAL, LAVENDER, SAGE]) == SKY
    assert next_column_color([SAGE, TEAL]) == LAVENDER  # a gap is filled first


def test_all_used_picks_least_used_not_last():
    # all five once: least-used tie, the last column's colour (TEAL) is skipped
    assert next_column_color([PINK, SKY, SAGE, LAVENDER, TEAL]) == LAVENDER
    # TEAL and LAVENDER used twice; SAGE is the least-used left in palette order
    assert next_column_color([TEAL, LAVENDER, SAGE, SKY, PINK, TEAL, LAVENDER]) == SAGE
    # the only least-used colour is the last column's, so the next least-used wins
    assert next_column_color([TEAL, TEAL, LAVENDER, LAVENDER, SAGE, SAGE, SKY, SKY, PINK]) == TEAL


def test_column_colours_stay_clear_of_priority_like_hues():
    # Ported from web/src/theme.test.ts: the owner's rule that a column colour
    # must never be confusable with a priority colour.
    for hex_ in COLUMN_COLORS:
        h, s = hsl_hue_saturation(hex_)
        assert s >= 0.4
        assert not (0 <= h <= 60)
        assert not (340 <= h <= 360)
        assert hex_ not in ("#fbc54b", "#f7bba5", "#fffaf1")

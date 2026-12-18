"""Column colour palette and the picker for a new column's colour."""
from collections import Counter
from collections.abc import Sequence

COLUMN_COLORS: tuple[str, ...] = ("#93d2ca", "#c9b8ef", "#bcdba3", "#a9cff0", "#f2b8d4")


def next_column_color(colors_in_board_order: Sequence[str]) -> str:
    """Pick the colour for a new column.

    First palette colour no column uses. If all are used, the least-used colour
    other than the last column's; ties go to palette order.
    """
    counts = Counter(colors_in_board_order)
    unused = [c for c in COLUMN_COLORS if counts[c] == 0]
    if unused:
        return unused[0]
    last = colors_in_board_order[-1] if colors_in_board_order else None
    candidates = [c for c in COLUMN_COLORS if c != last]
    return min(candidates, key=lambda c: counts[c])

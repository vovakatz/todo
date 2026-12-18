# Columns Keep Their Colour Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each column stores its own colour, so moving or renaming it never changes its colour.

**Architecture:** The server owns the five-colour palette and a pure function that picks a new column's colour. A migration adds `board_columns.color` and fills it from each column's current position, so nothing changes on screen at upgrade. The API returns `color` with every column. The front end paints `column.color` instead of working colour out from the index.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic (SQLite, `render_as_batch=True`), pytest; React + TypeScript, Vite, vitest.

**Spec:** `docs/superpowers/specs/2026-12-18-column-colours-design.md`

## Global Constraints

- Palette, in this order: teal `#93d2ca`, lavender `#c9b8ef`, sage `#bcdba3`, sky `#a9cff0`, pink `#f2b8d4`.
- Colours are stored as lower-case `#rrggbb`.
- `color` can't be set or changed through the API (not in `ColumnCreate` or `ColumnUpdate`).
- Moving or renaming a column never changes its colour.
- New column: first palette colour (palette order) no column uses; if all are used, the least-used colour that isn't the current last column's (by position); ties go to palette order.
- Work on `main`, no branches. Never stage `.idea/`. Don't push.
- Server tests: `cd server && uv run pytest -q`. Web: `cd web && npx vitest run`, `npm run build`, `npm run lint`.

## Review Focus

- **Live board edited before the upgrade** (columns reordered, one removed, more than five added, so ids don't match positions): each column gets palette[*i* mod 5] by current position, and cards keep pointing at their columns after the table is rebuilt. Test: Task 2 `test_0002_colours_existing_columns_by_current_position`.
- **Remove a column, then add one:** the new column reuses the freed colour instead of repeating one. Test: Task 2 `test_new_column_reuses_a_removed_columns_colour`.
- **"Last column" means last by position, not by id:** after a column is moved to the end, a new sixth column must not match it. Test: Task 2 `test_sixth_column_avoids_the_last_column_by_position`.
- **Move left/right, including at the edges:** every column's colour stays the same. Test: Task 2 `test_move_and_rename_keep_colours`.
- **Six or more columns:** a new column never matches the column it lands next to, and the least-used colour wins. Test: Task 1 `test_all_used_picks_least_used_not_last`.

---

### Task 1: Server palette and colour picker

**Files:**
- Create: `server/app/palette.py`
- Test: `server/tests/test_palette.py`

**Interfaces:**
- Produces: `COLUMN_COLORS: tuple[str, ...]` (the five colours, palette order) and `next_column_color(colors_in_board_order: Sequence[str]) -> str` in `app.palette`. The argument is the existing columns' colours ordered by position; its last element is the last column's colour.

- [ ] **Step 1: Write the failing tests** in `server/tests/test_palette.py`

```python
from app.palette import COLUMN_COLORS, next_column_color

TEAL, LAVENDER, SAGE, SKY, PINK = "#93d2ca", "#c9b8ef", "#bcdba3", "#a9cff0", "#f2b8d4"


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
        h, s = hsl_hue_saturation(hex_)  # helper in this file: hue in degrees, HSL saturation 0..1
        assert s >= 0.4
        assert not (0 <= h <= 60)
        assert not (340 <= h <= 360)
        assert hex_ not in ("#fbc54b", "#f7bba5", "#fffaf1")
```

`hsl_hue_saturation` is a small helper in the test file (`colorsys.rgb_to_hls` gives the same hue and saturation as the web test's `hsl`).

- [ ] **Step 2: Run to verify it fails**

Run: `cd server && uv run pytest tests/test_palette.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'app.palette'`

- [ ] **Step 3: Implement `app/palette.py`**

`COLUMN_COLORS` as above. `next_column_color` follows the rule in Global Constraints. Use `collections.Counter`, and `min` over the palette minus the last colour, keyed by count (`min` keeps palette order on ties).

- [ ] **Step 4: Run to verify it passes**

Run: `cd server && uv run pytest tests/test_palette.py -q`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add server/app/palette.py server/tests/test_palette.py
git commit -m "feat(server): column palette and new-column colour picker"
```

---

### Task 2: Columns store their colour (migration, model, API)

**Files:**
- Create: `server/migrations/versions/0002_column_color.py`
- Create: `server/tests/test_migrations.py`
- Modify: `server/app/db.py` (`run_migrations`)
- Modify: `server/app/models.py` (`BoardColumn`)
- Modify: `server/app/api/schemas.py` (`ColumnOut`)
- Modify: `server/app/api/columns.py` (`create_column`)
- Test: `server/tests/test_columns.py`, `server/tests/test_foundation.py`

**Interfaces:**
- Consumes: `next_column_color`, `COLUMN_COLORS` from Task 1.
- Produces: `run_migrations(database_path: Path, revision: str = "head") -> None`; `BoardColumn.color: Mapped[str]` (`String(7)`, not null); `ColumnOut.color: str`, so every column in `/api/board` and the column endpoints carries `"color": "#rrggbb"`.

- [ ] **Step 1: Write the failing migration test** in `server/tests/test_migrations.py`

`test_0002_colours_existing_columns_by_current_position(tmp_path)`:
1. Call `run_migrations(db, "0001")`. Then, with a plain `sqlalchemy.create_engine(f"sqlite:///{db}")` and raw `text()` SQL, make the board look edited: delete `In Progress`, give `Done` position 0 and `Backlog` position 1, and insert `A`, `B`, `C`, `D` at positions 2–5. Insert one member and one card in `Backlog` (all NOT NULL fields filled; `created_at`/`updated_at` as `'2026-12-01 00:00:00'`).
2. Call `run_migrations(db)`.
3. Assert:

```python
assert rows("SELECT name, color FROM board_columns ORDER BY position") == [
    ("Done", "#93d2ca"), ("Backlog", "#c9b8ef"), ("A", "#bcdba3"),
    ("B", "#a9cff0"), ("C", "#f2b8d4"), ("D", "#93d2ca")]
assert card_column_id == backlog_id          # the card still points at Backlog
assert color_notnull == 1                    # from PRAGMA table_info(board_columns)
```

Dispose the engine at the end of the test.

- [ ] **Step 2: Write the failing API tests**

In `server/tests/test_foundation.py`, extend `test_seeded_columns_and_priorities` to assert `[(c.name, c.color) ...] == [("Backlog", "#93d2ca"), ("In Progress", "#c9b8ef"), ("Done", "#bcdba3")]`.

In `server/tests/test_columns.py` add:

- `test_new_columns_get_unused_colours`: add `Waiting` and `Shopping`. Their responses have `color` `#a9cff0` then `#f2b8d4`.
- `test_move_and_rename_keep_colours`: note `{id: color}` from `/api/board`. Move `Done` left, move `Backlog` left (edge, no-op), move `In Progress` right, rename `Backlog`. `{id: color}` from `/api/board` is unchanged.
- `test_new_column_reuses_a_removed_columns_colour`: remove empty `In Progress` (`#c9b8ef`), add `Waiting`. Its colour is `#c9b8ef`.
- `test_sixth_column_avoids_the_last_column_by_position`: add `A` (sky) and `B` (pink), so all five are used once. Move `Backlog` (teal) right four times so it is last by position. Add `C`. Its colour is `#c9b8ef`, not `#93d2ca`. Without the position order it would be teal, because `Backlog` has the lowest id.
- `test_color_cannot_be_set_through_the_api`: `POST /api/columns {"name": "X", "color": "#000000"}` gives a palette colour. `PATCH` with `{"color": "#000000"}` leaves the colour unchanged.

- [ ] **Step 3: Run to verify they fail**

Run: `cd server && uv run pytest tests/test_migrations.py tests/test_columns.py tests/test_foundation.py -q`
Expected: FAIL. `run_migrations()` takes no revision; `color` is missing from models and responses.

- [ ] **Step 4: Implement**

- `run_migrations`: add `revision: str = "head"` and pass it to `command.upgrade`.
- Migration `0002` (revision `"0002"`, down_revision `"0001"`): keep its own copy of the five colours, not an import from `app.palette`. Inside `op.batch_alter_table("board_columns")`, add `color` as `sa.String(7)`, nullable. Then set each row's colour to `PALETTE[i % 5]`, with *i* its index in `ORDER BY position, id`. Then, in a second batch block, `alter_column("color", nullable=False)`. Downgrade drops the column in a batch block.
- `BoardColumn.color: Mapped[str] = mapped_column(String(7))`.
- `ColumnOut`: add `color: str`.
- `create_column`: read existing colours with `select(BoardColumn.color).order_by(BoardColumn.position, BoardColumn.id)`, then set `color=next_column_color(...)`.

- [ ] **Step 5: Run the whole server suite**

Run: `cd server && uv run pytest -q`
Expected: all pass (78 earlier + 4 from Task 1 + 6 new tests here = 88)

- [ ] **Step 6: Commit**

```bash
git add server/migrations/versions/0002_column_color.py server/tests/test_migrations.py \
  server/app/db.py server/app/models.py server/app/api/schemas.py server/app/api/columns.py \
  server/tests/test_columns.py server/tests/test_foundation.py
git commit -m "feat(server): columns keep a saved colour; migration fills today's colours"
```

---

### Task 3: Board paints each column's saved colour

**Files:**
- Modify: `web/src/types.ts` (`Column`)
- Modify: `web/src/components/Board.tsx` (the `board.columns.map` that passes `color`)
- Modify: `web/src/theme.ts` (remove `COLUMN_COLORS` and `columnColor`)
- Modify: `web/src/theme.test.ts` (remove the `columnColor` describe block; the hue check now lives in `server/tests/test_palette.py`)

**Interfaces:**
- Consumes: `color: string` on every column from `/api/board` (Task 2).
- Produces: `Column.color: string` in `types.ts`.

- [ ] **Step 1: Make the change**

Add `color: string` to `Column`. In `Board.tsx`, pass `color={column.color}`, drop the `columnColor` import, and drop the map's `index` if nothing else uses it. In `theme.ts`, remove `COLUMN_COLORS` and `columnColor`, keeping `tagStyle` and its helpers. In `theme.test.ts`, remove the `columnColor` block, the `hsl` helper and the `COLUMN_COLORS`/`columnColor` imports, keeping the `tagStyle` tests.

- [ ] **Step 2: Check nothing else references the removed exports**

Run: `cd web && grep -rn "columnColor\|COLUMN_COLORS" src`
Expected: no output

- [ ] **Step 3: Build, lint and test**

Run: `cd web && npm run build && npm run lint && npx vitest run`
Expected: build succeeds, lint reports no errors, all vitest tests pass (two fewer than the 26 before)

- [ ] **Step 4: Check it in the browser**

Start the server and Vite dev server as `README.md` "Local development" describes; the dev database upgrades itself on start. Sign in as the admin, either with Google on localhost or with a session cookie signed with the dev `SESSION_SECRET`, as in the original build's browser checks. Then:
1. Note the colours: Backlog teal, In Progress lavender, Done sage.
2. Use the ⋯ menu to move Done left. Done stays sage and In Progress stays lavender.
3. Add a column. It is sky.
4. Reload. Colours are the same.

Then stop both servers.

- [ ] **Step 5: Commit**

```bash
git add web/src/types.ts web/src/components/Board.tsx web/src/theme.ts web/src/theme.test.ts
git commit -m "feat(web): columns show their saved colour"
```

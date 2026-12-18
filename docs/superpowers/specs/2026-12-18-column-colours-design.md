# Columns Keep Their Colour: Design

Date: 2026-12-18
Status: approved 2026-12-18

## Intent

Columns can already be moved with **Move left** and **Move right** in the
admin ⋯ menu, and their cards go with them. Since the restyle, though, a
column's colour comes from where it sits (first teal, then lavender…), so a
moved column changes colour. The owner wants a column to **keep its colour once
it has one**, wherever it is moved.

## Goals

- Every column has its own saved colour, shown the same on every device.
- Moving or renaming a column never changes its colour.
- Nothing looks different right after the update. Each column keeps the colour
  it shows today until someone moves a column.

## Non-goals

- Choosing or changing a column's colour by hand.
- Dragging columns to move them. The existing menu items are enough (owner,
  2026-12-18).
- Any change to who can move columns (still admins only).

## Anti-goals

- Columns changing colour on the live board just because the update was
  installed.
- Giving a new column a colour another column already has while there are unused colours left.

## Approaches

1. **Save the colour on each column in the database (chosen by the owner).**
   Every device agrees. The update keeps today's colours, and new columns can
   pick a colour that isn't already in use. Cost: a database migration plus
   small server and front-end changes.
2. **Work out the colour from the column's id.** Only the front end changes.
   Rejected: if columns were added or removed on the live board, ids no longer
   match positions, so columns could change colour after the update. New
   columns could also repeat a colour while others are still free.
3. **Remember colours in each browser.** Dropped: each device would show
   different colours.

## Design

- **Palette:** unchanged: teal `#93d2ca`, lavender `#c9b8ef`, sage `#bcdba3`,
  sky `#a9cff0`, pink `#f2b8d4`, in that order. The server owns the list now,
  because it assigns the colours. The front end just shows `column.color`.
- **Database:** `board_columns` gets a required `color` field (`#rrggbb`).
  Migration `0002` adds it and fills it for existing columns from their current
  position: the column at position *i* gets palette colour *i mod 5*, exactly
  what the board shows today. The migration keeps its own copy of the palette,
  so a later palette change in the app can't alter what it did.
- **New columns:** get the first palette colour (in palette order) that no
  column uses. If all five are taken, they get the least-used colour, never the
  colour of the current last column (the new column lands next to it). Ties
  go to palette order. A removed column's colour becomes free again.
- **API:** `color` is added to the column in every response (`/api/board` and
  the column endpoints). It can't be set through the API.
- **Front end:** `Column` type gets `color`. The board passes `column.color`
  instead of `columnColor(index)`, and `columnColor` and its tests are removed.
- **Neighbours:** the restyle rule "neighbouring columns never match" is
  dropped. With five or fewer columns every column has its own colour, so
  neighbours can't match. With six or more, moving columns can put two columns
  of the same colour side by side, and the owner accepts that. This supersedes
  "a moved column takes the colour of its new place" in
  `2026-12-17-funky-restyle-design.md`.

## Testing

- Server: migration fills existing columns from position; new columns get the
  first unused colour, then the least-used that isn't the last column's; moving
  and renaming keep the colour; `color` appears in `/api/board`.
- Front end: build, lint and existing tests pass. Checked by hand in the
  browser: move a column and see it keep its colour.

## Left to the builder

- Where the palette constant lives on the server.

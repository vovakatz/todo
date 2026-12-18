# Family ToDo: funky restyle (short design)

Status: approved 2026-12-17. Builds on the finished board (`feat/family-todo-board`).

## Why

The board works, but it looks plain and businesslike. The family wants it to feel fun. The model is a reference page the owner picked:

- a cream background with dark navy text and a charcoal band;
- blocks in mustard, teal and peach;
- chunky dark outlines with hard, offset shadows;
- a bold, rounded sans-serif font;
- small doodles (dashes, squiggles).

Of the mockups shown, the owner chose **A, "colourful columns"**: each column is a pastel block, and the cards sit on it in cream.

## Goals, non-goals, anti-goals

- **Goal:** every screen gets the new look:
  - the board
  - the card dialog
  - the sign-in and "not on the family list" pages
  - Settings
  - menus, toasts and confirmations
- **Functional change (owner's request):** every card shows its priority as a tag, including Normal.
- **Non-goals:**
  - no server behaviour or database changes. The two small pages the server draws itself ("not on the family list" and the sign-in error) only get the new colours;
  - no other behaviour changes;
  - no dark version.
- **Anti-goals:**
  - A column's colour must never be confusable with a priority colour (owner's requirement).
  - The board must still read well and drag well on a 360 px phone, and long words must still wrap.

## Approaches

- **Chosen: restyle in place.** Replace the colour settings and rules in `web/src/styles.css`, and make small markup changes in a few components.
- **Not chosen: a styling toolkit (for example Tailwind).** It would rewrite every screen's markup to get a look that one stylesheet can deliver.
- **Not chosen: loading the font from Google at runtime.** It adds a request to Google on every visit. The font is bundled with the app instead.

The owner left the how to me; these are my calls.

## The design

- **Palette.**
  - Page: cream `#f8f1e3`.
  - Card and dialog surface: `#fffaf1`.
  - Text and outlines: ink `#1f2a37`.
  - Header bar: charcoal `#2d2d2d`.
  - Mustard `#fbc54b` is for primary buttons and the logo mark only.
  - Peach `#f7bba5` is for initials avatars only.
- **Columns.**
  - Pastel background chosen by the column's position, cycling through teal `#93d2ca`, lavender `#c9b8ef`, sage `#bcdba3`, sky `#a9cff0` and pink `#f2b8d4`, then repeating.
  - A moved column takes the colour of its new place. Neighbours never match.
  - 2 px ink outline, rounded corners, and a hard shadow `6px 6px 0` in ink.
  - The card count sits in a cream bubble.
  - "+ Add card" and "+ Add column" are dashed outlines.
- **Cards.**
  - Cream surface, 2 px ink outline, hard shadow `3px 3px 0` in ink.
  - A bottom row holds, in order: the priority tag, the deadline tag, and the assignee's avatar on the right.
  - The coloured priority stripe and the "Urgent"-only flag are gone; the tag replaces them.
- **Priority tags.**
  - Every card shows one: a pill with the priority's name and the colour stored in the database (Urgent `#d93025`, High `#f29900`, Low `#9aa0a6`).
  - A priority with no colour (Normal, or any added later) is a cream pill with an ink outline.
  - The text on a tag is white or ink, whichever contrasts more with its colour, so Low gets ink text.
  - The column palette has no reds, oranges, yellows or greys, and no cream, so tags and columns can't be confused.
- **Deadlines:** a pill with a dashed outline. An overdue deadline turns red, in both its text and its outline.
- **Done columns** (columns marked "counts as done"):
  - the card title is struck through and muted, with a tick badge;
  - its tags and avatar stay visible.
- **Avatars:**
  - A Google profile photo, when there is one, as today.
  - Otherwise initials on peach with an ink outline. This replaces the per-person colours, which could look like priority colours.
- **Header:**
  - A charcoal bar with a mustard logo mark (✦) and "Family ToDo" in cream.
  - The menu button (your name and ☰) becomes a mustard pill.
  - The menu keeps the same items as today.
- **Buttons:**
  - Primary: a mustard pill with an ink outline and a hard shadow.
  - Secondary: a cream pill with an ink outline.
  - Danger: red.
  - Keyboard focus stays clearly visible.
- **Dialogs, menus, toasts:** a cream surface, an ink outline, and a hard shadow.
- **Sign-in page:** the cream page with a big bold title, the mustard "Sign in with Google" button, and a doodle or two.
- **Font:** Plus Jakarta Sans (weights 500–800), bundled with the web app through its npm package (`@fontsource`), with the system font as a fallback.
- **Doodles:** a dashes doodle in a corner of the board background. It is purely decorative: it can't be clicked and never covers cards. It's hidden on small screens.
- **Light only:** the dark-mode colours are removed.

Mockup: `.superpowers/brainstorm/…/content/board-style-a3.html` (git-ignored). The names and tasks in it are made up.

## Left to the builder

- Exact spacing, sizes and hover states.
- How the drag overlay looks (it may tilt slightly).
- How Settings tables and form fields adapt the style.

Drag and drop, the dialog flows and the layout on phones must behave exactly as before.

## How we'll know it's right

- **Tests:** the existing server and web tests still pass.
- **Browser checks** (headless, in Chromium):
  - The board, card dialog, Settings and sign-in page are screenshotted at 1280 px and 360 px wide.
  - The page never scrolls sideways at 360 px.
  - The existing mouse, touch and keyboard drag checks still pass.
- **Owner review:** the owner looks at the screenshots or the running app.

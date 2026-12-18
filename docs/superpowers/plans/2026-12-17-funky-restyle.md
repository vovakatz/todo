# Funky Restyle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every screen of the Family ToDo board the approved cream / pastel / hard-shadow look (mockup A), and show a priority tag on every card. Nothing else changes.

**Architecture:**
- Restyle in place. `web/src/styles.css` keeps its structure; its colour settings and rules are replaced.
- A new `web/src/theme.ts` holds the two pieces of colour logic: the column colour by position, and a priority tag's colours.
- A few components get small markup changes: Column, CardTile, Avatar, Header, Board, SignIn.
- The font is bundled through `@fontsource/plus-jakarta-sans`.
- On the server, only the HTML of `_page` in `server/app/auth.py` changes.

**Tech Stack:** React 19 + TypeScript 7 + Vite 8, Vitest; FastAPI/pytest for the one server page; Playwright (scratch harness) for browser checks.

**Spec:** `docs/superpowers/specs/2026-12-17-funky-restyle-design.md` (approved 2026-12-17). Mockup: `.superpowers/brainstorm/63745-1797562457/content/board-style-a3.html`.

## Global Constraints

- **Branch:** work on `feat/funky-restyle` and commit per task. Never push or merge.
- **Lockfile:** `web/package-lock.json` already carries the owner's uncommitted name fix (`"web"` → `"family-todo-web"`). Commit it together with the font install in Task 2.
- **No behaviour changes.** Don't touch:
  - the drag logic in `Board.tsx` (`targetAt`, `keyboardCoordinates`, `onDrag*`, `updateTarget`), nor `ordering.ts`;
  - `useBoard.ts`, `liveStream.ts`, `api.ts`, `dates.ts`;
  - any server code except `_page` in `auth.py`.
- **Palette, exact values:**
  - cream page `#f8f1e3`
  - surface `#fffaf1`
  - ink `#1f2a37`
  - charcoal `#2d2d2d`
  - mustard `#fbc54b`, for primary buttons and the logo mark only
  - peach `#f7bba5`, for initials avatars only
  - danger and overdue red `#d93025`
- **Column colours, in this order, repeating:** teal `#93d2ca`, lavender `#c9b8ef`, sage `#bcdba3`, sky `#a9cff0`, pink `#f2b8d4`. A column's colour comes from its index in `board.columns`.
- **Priority tags:**
  - Background is the priority's database colour; text is `#ffffff` or `#1f2a37`, whichever has the higher WCAG contrast.
  - A priority with no colour gets background `#fffaf1` and ink text.
  - Every tag has a 1.5px ink outline.
- **Shapes:**
  - Columns: 2px ink outline, radius 18px, shadow `6px 6px 0 #1f2a37`.
  - Cards: 2px ink outline, radius 12px, shadow `3px 3px 0 #1f2a37`.
  - Primary buttons: mustard pill, 2px ink outline, shadow `3px 3px 0 #1f2a37`.
  - Dialogs: surface colour, 2px ink outline, radius 18px, shadow `6px 6px 0 #1f2a37`.
- **Font:** Plus Jakarta Sans, weights 500/600/700/800, from `@fontsource/plus-jakarta-sans` (5.x), with `system-ui, sans-serif` as the fallback. Nothing is loaded from Google at runtime.
- **Light only:**
  - Remove the `prefers-color-scheme: dark` block and set `color-scheme: light`.
  - The `theme-color` meta is `#2d2d2d`.
- **Keep everything that already works on phones:**
  - `overflow-wrap: anywhere` on titles and names;
  - no sideways page scroll at 360px;
  - columns snap at `min(85vw, 320px)` below 900px;
  - 44px minimum tap targets;
  - a visible `:focus-visible` style.
- **Browser harness.** Scratch dir `E=/private/tmp/claude-501/s/959922484416/scratchpad/e2e`, with Playwright installed. It contains:
  - `serve.sh`, which serves `web/dist` on :8010 with a throwaway database (`SESSION_SECRET=e2e-secret-e2e-secret-e2e-secret-e2e`, admin `admin@example.com`);
  - `cookie.txt`, a signed `todo_session` for member 1;
  - `drag.mjs` (8 checks) and `phone.mjs` (5 checks).
  
  If the directory is gone, recreate it. The cookie is `itsdangerous.TimestampSigner(secret).sign(base64(json {"member_id": 1}))`, made with `uv run python` in `server/`. Rebuild `web/dist` (`npm run build`) before every browser run.

## Review Focus

1. **Hard shadows clipped by scrolling containers.** Card shadows sit inside `.column-body` (`overflow-y: auto`) and column shadows inside `.board` (`overflow-y: hidden`). The shadows on the right and bottom of the last card and of a full-height column must stay fully visible. This is a visual check in Task 6, on a column long enough to scroll.
2. **A pale or missing priority colour.** For Normal (null) or a pale colour added later, the tag text must still be readable. Unit tests in Task 1 cover this.
3. **More than five columns.** The 6th column wraps back to teal, and two neighbours never share a colour. Unit test in Task 1.
4. **A 360px phone with a full tag row** (priority, "Overdue · Dec 15", avatar) and a 200-character unbroken title. The row wraps, and the page never scrolls sideways. Browser check in Task 6.
5. **Keyboard focus on the new styles.** A focused card, mustard button or field shows a clearly visible ring on cream and on every column colour. Browser check in Task 6.

---

### Task 1: Colour logic

**Files:**
- Create: `web/src/theme.ts`
- Test: `web/src/theme.test.ts`

**Interfaces:**
- Produces:
  - `export const COLUMN_COLORS: readonly string[]` (the five column hex values, in order).
  - `export function columnColor(index: number): string`.
  - `export function tagStyle(color: string | null): { background: string; color: string }`.

- [ ] **Step 1: Write the failing tests** in `web/src/theme.test.ts`:
  - `columnColor cycles through the five pastels`:
    - `columnColor(0) === '#93d2ca'`, `columnColor(1) === '#c9b8ef'`, `columnColor(4) === '#f2b8d4'`, `columnColor(5) === '#93d2ca'`, `columnColor(7) === '#bcdba3'`.
    - For every `i` from 0 to 20, `columnColor(i) !== columnColor(i + 1)`.
  - `column colours stay clear of priority-like hues`:
    - Using an hsl helper written in the test file, every `COLUMN_COLORS` entry has saturation ≥ 0.4, so it isn't grey.
    - Its hue is not in [0, 60] and not in [340, 360], so it isn't red, orange or yellow.
    - None of them equals mustard `#fbc54b`, peach `#f7bba5` or `#fffaf1`.
  - `tagStyle picks readable text`:
    - `tagStyle('#d93025')` → `{ background: '#d93025', color: '#ffffff' }`.
    - `tagStyle('#f29900').color === '#1f2a37'`.
    - `tagStyle('#9aa0a6').color === '#1f2a37'`.
    - `tagStyle(null)` → `{ background: '#fffaf1', color: '#1f2a37' }`.
    - `tagStyle('#ffffff').color === '#1f2a37'`.

- [ ] **Step 2: Run to see them fail**

Run: `cd web && npm test -- --run src/theme.test.ts`
Expected: FAIL, because the module `./theme` is not found.

- [ ] **Step 3: Implement `web/src/theme.ts`.** `tagStyle` uses WCAG relative luminance and contrast ratio, and accepts `#rrggbb`. Export no other symbols.

- [ ] **Step 4: Run the whole web suite**

Run: `cd web && npm test -- --run`
Expected: PASS, 26 tests (23 existing + 3 new).

- [ ] **Step 5: Commit**

```bash
git add web/src/theme.ts web/src/theme.test.ts
git commit -m "feat(web): column colours and priority tag colours"
```

### Task 2: Foundations — font, palette, controls, header

**Files:**
- Modify:
  - `web/package.json` and `web/package-lock.json` (the font dependency)
  - `web/src/main.tsx` (font imports)
  - `web/src/styles.css`: `:root`, the dark block, base elements, `.button*`, form fields, `:focus-visible`, `.header`, `.app-name`, `.menu-button`
  - `web/src/components/Header.tsx` (logo mark)
  - `web/index.html` (`theme-color`)
  - `web/public/favicon.svg`

**Interfaces:**
- Produces these CSS custom properties, used by Tasks 3–4:
  - colours: `--bg`, `--surface`, `--ink`, `--muted` (`#5b6472`), `--charcoal`, `--mustard`, `--peach`, `--danger`, `--overdue`;
  - shadows: `--shadow-card` (`3px 3px 0 var(--ink)`), `--shadow-col` (`6px 6px 0 var(--ink)`);
  - `--radius` (12px).
- Remove the variables nothing uses any more: `--column`, `--line`, `--accent`, `--accent-ink`, `--shadow`. Replace each use in this task or in Tasks 3–4.

- [ ] **Step 1: Install the font**

Run: `cd web && npm i @fontsource/plus-jakarta-sans@^5`
Expected: added to `dependencies`. `git diff package-lock.json` shows the new package plus the owner's name fix.

- [ ] **Step 2: Wire the font and the palette.**
  - In `main.tsx`, import `@fontsource/plus-jakarta-sans/{500,600,700,800}.css` before `./styles.css`.
  - Set the `:root` values from Global Constraints, with `font-family: 'Plus Jakarta Sans', system-ui, sans-serif` and `color-scheme: light`.
  - Delete the dark-mode block.
- [ ] **Step 3: Restyle the controls.**
  - `.button`: a cream pill with a 2px ink outline, weight 700, and a minimum height of 44px.
  - `.button.primary`: mustard with `--shadow-card`. Pressed (`:active`): translate 2px and shrink the shadow to `1px 1px 0`.
  - `.button.danger`: red with white text.
  - Inputs, selects and textareas: cream with a 2px ink outline and radius 10px.
  - `:focus-visible`: `outline: 3px solid var(--ink); outline-offset: 2px`.
- [ ] **Step 4: Restyle the header.**
  - `.header` is a charcoal bar with cream text.
  - In `Header.tsx`, put `<span className="logo-mark" aria-hidden="true">✦</span>` inside the `.app-name` button, before the name. It's a mustard circle with a 2px cream outline, and the name is weight 800.
  - `.menu-button` becomes a mustard pill with an ink outline and a `3px 3px 0` cream shadow.
  - In `index.html`, set `theme-color` to `#2d2d2d`.
  - The favicon becomes a 32×32 charcoal rounded square holding a mustard circle and an ink ✦, drawn as a path, not as text.
- [ ] **Step 5: Verify**

Run: `cd web && npm test -- --run && npm run build`
Expected: 26 tests pass, and the build succeeds with no type errors.

Run: `grep -n "prefers-color-scheme\|--accent\|--line\|--column\b" web/src/styles.css`
Expected: only uses that Tasks 3–4 will replace remain. Note them in the ledger.

- [ ] **Step 6: Commit**

```bash
git add web/package.json web/package-lock.json web/src/main.tsx web/src/styles.css web/src/components/Header.tsx web/index.html web/public/favicon.svg
git commit -m "feat(web): bundled font, cream palette, new controls and header"
```

### Task 3: Board — coloured columns, card tags, done cards, avatars

**Files:**
- Modify:
  - `web/src/components/Column.tsx`: new `color` prop, which sets `--col-bg` on the section.
  - `web/src/components/Board.tsx`: pass `columnColor(index)`; remove `showPriorityName` and `topRank`; add the doodle.
  - `web/src/components/CardTile.tsx`: the tag row, done styling, and removal of the stripe and flag.
  - `web/src/components/Avatar.tsx`: the fallback becomes peach.
  - `web/src/styles.css`: the board, column, card, tag, avatar, overlay and doodle rules.
- Create: `$E/style.mjs`, the browser checks (scratch; not committed).

**Interfaces:**
- Consumes `columnColor` and `tagStyle` from Task 1, and the CSS variables from Task 2.
- Produces markup that Task 6 checks:
  - `.column` has `style="--col-bg: …"`.
  - Each card has exactly one `.tag.priority`, with the priority's name as its text and `tagStyle(...)` as its inline style.
  - The deadline is `.tag.deadline`, plus `.overdue` when it's late.
  - Cards in a `counts_as_done` column carry the class `done` and contain `.tick`.
- `CardTileProps` loses `showPriorityName`.

- [ ] **Step 1: Write the browser checks in `$E/style.mjs`, and watch them fail.**
  - **Setup through the API**, as `drag.mjs` does:
    - Delete all cards. Add a column named "Someday" if there are fewer than 4.
    - Create these cards:
      - "High card", High, in Backlog, deadline yesterday (local date), assigned to member 1;
      - "Normal card", priority omitted (so the server's default applies), deadline in 5 days;
      - "Low card", Low;
      - "Urgent card", Urgent, in In Progress;
      - "Done card", in Done.
    - Load `/` at 1280×800.
  - **Assertions:**
    - (a) Every `.board .card` has exactly one `.tag.priority`, and the tag on "Normal card" reads `Normal`.
    - (b) The computed `background-color` of the first four `.column` elements is, in order, `rgb(147, 210, 202)`, `rgb(201, 184, 239)`, `rgb(188, 219, 163)`, `rgb(169, 207, 240)`.
    - (c) No column background equals any `.tag.priority` background.
    - (d) "Done card" has the class `done` and contains `.tick`.
    - (e) Initials avatars without a photo have a computed background of `rgb(247, 187, 165)`.
    - (f) "High card"'s `.tag.deadline` has the class `overdue`.

  Run: `cd web && npm run build && $E/serve.sh &` (wait for `/healthz`), then `node $E/style.mjs`.
  Expected: FAIL on at least (a), (b), (d), (e) and (f), because the old markup has no `.tag` elements and no column colours. (c) may pass only because there are no tags yet.

- [ ] **Step 2: Implement the markup.**
  - In `Board.tsx`, `board.columns.map((column, index) => …)` passes `color={columnColor(index)}` through `SortableColumn` to `Column`.
  - **CardTile renders, in order:**
    - a title row (`.card-title` plus `.tick` with `aria-hidden` when the column `counts_as_done`);
    - a `.card-meta` row with `.tag.priority` (when the priority is known), `.tag.deadline` when there's a deadline (keeping the existing "Overdue · " text), and the avatar pushed to the right.
  - **Delete:** the `--stripe` style, `.card-flag`, and `showPriorityName` everywhere it appears, including `topRank` in the `lookups` of `Board.tsx`.
  - **Avatar:** delete the `hsl(...)` inline background, so `.avatar` styles the fallback as peach with ink text and a 2px ink outline. Photos keep the 2px ink outline.
  - **Doodle:** `Board` renders an `<svg className="doodle" aria-hidden="true">` with the dashes shape from the mockup.
- [ ] **Step 3: Implement the styles.**
  - **Columns:**
    - background `var(--col-bg)`, a 2px ink outline, radius 18px and `--shadow-col`;
    - `.count` in a cream bubble with an ink outline;
    - `.add-card` and `.add-column` with dashed 2px ink outlines, 44px minimum height.
  - **Room for the shadows:**
    - `.column-body` gets at least 6px of padding on the right and bottom, so card shadows show.
    - `.board` gets at least 8px of extra padding on the right and bottom, and `.column` gets `max-height: calc(100% - 8px)`, so column shadows show.
  - **Drop highlight:** `.column-body.drop-active` gets a background of `rgb(255 255 255 / 0.35)`.
  - **Cards:**
    - `.card` uses the card shape from Global Constraints.
    - The title is weight 700 and keeps `overflow-wrap: anywhere`.
    - `.card.done .card-title` is struck through at opacity 0.6.
    - `.tick` is a 22px cream circle with an ink outline.
  - **Tags:**
    - `.tag` is a pill: 11–12px, weight 800, 1.5px ink outline.
    - `.tag.deadline` has a transparent background and a dashed outline.
    - `.tag.deadline.overdue` uses `--overdue` for its text and outline.
    - `.card-meta` wraps.
  - **Drag overlay:** `.overlay .card` is rotated 2deg and gets the larger column shadow.
  - **Doodle:**
    - `.doodle` is `position: fixed`, bottom-right, with `pointer-events: none` and `z-index: 0`.
    - The columns are `position: relative; z-index: 1`.
    - `display: none` below 900px.
- [ ] **Step 4: Verify**

Run: `cd web && npm test -- --run && npm run build`, restart `serve.sh`, then `node $E/style.mjs && node $E/drag.mjs && node $E/phone.mjs`.
Expected:
- the unit tests pass (26) and the build succeeds;
- `style.mjs` passes all checks;
- `drag.mjs` passes 8/8 and `phone.mjs` 5/5, so the overlay tilt and the new markup haven't changed drag targeting.

- [ ] **Step 5: Commit**

```bash
git add web/src/components/Column.tsx web/src/components/Board.tsx web/src/components/CardTile.tsx web/src/components/Avatar.tsx web/src/styles.css
git commit -m "feat(web): colourful columns, a priority tag on every card, done ticks"
```

### Task 4: Dialogs, menus, toasts, Settings, sign-in

**Files:**
- Modify:
  - `web/src/styles.css`: `.dialog*`, `::backdrop`, `.field*`, `.notice*`, `.form-error`, `.menu-list`, `.toast`, `.banner`, `.loading`, `.settings*`, `.member*`, `.toggle`, `.link-button`, `.icon-button`, `.signin*`
  - `web/src/components/SignIn.tsx`: add the doodles.

**Interfaces:** consumes the Task 2 variables. No changes to props or markup, except the decorative SVGs in SignIn.

- [ ] **Step 1: Restyle the dialogs.**
  - `.dialog` uses the dialog shape from Global Constraints; `::backdrop` is `rgb(31 42 55 / 0.45)`.
  - `.dialog-title` is weight 800, about 22px.
  - Fields use the Task 2 inputs. The read-only "Created" line is muted.
  - `.notice` is cream with an ink outline. `.notice.warn` (the version conflict) is `#fde1da` with a red outline and ink text.
  - `.form-error` is red.
- [ ] **Step 2: Restyle the menus, toasts, banners and loading screens.**
  - `.menu-list` is the surface colour with an ink outline, radius 12px and `4px 4px 0` ink shadow. Items are at least 44px tall, and hovering one turns it `#f8f1e3`. `.danger` items are red.
  - `.toast` is charcoal with cream text, a 2px ink outline and a mustard `3px 3px 0` shadow.
  - `.banner` is `#fde1da` with a red outline.
  - `.loading` uses cream and ink at weight 700.
- [ ] **Step 3: Restyle Settings.**
  - The heading is weight 800.
  - Each `.member` row is a surface card with an ink outline and `--shadow-card`.
  - `.toggle` uses the ink outline; when on, it's mustard.
  - `.add-member` is a surface card holding the Task 2 field and button styles.
  - `.link-button` is ink with an underline.
- [ ] **Step 4: Restyle the sign-in page.**
  - The cream page holds a `.signin-card`: surface colour, ink outline, radius 18px, `--shadow-col`.
  - The `h1` is weight 800, around 40px (clamped down on narrow screens).
  - The "Sign in with Google" button is the mustard `.button.primary`.
  - Two decorative SVGs (`aria-hidden`, `pointer-events: none`): a teal squiggle and the ink dashes, placed outside the card.
  - Nothing may cause sideways scroll at 360px.
- [ ] **Step 5: Verify**

Run: `cd web && npm test -- --run && npm run build`
Expected: the tests pass and the build succeeds.

Run: `grep -n "\-\-accent\|\-\-line\|\-\-column\b\|\-\-shadow\b" web/src/styles.css`
Expected: no matches.

- [ ] **Step 6: Commit**

```bash
git add web/src/styles.css web/src/components/SignIn.tsx
git commit -m "feat(web): restyle dialogs, menus, toasts, settings and sign-in"
```

### Task 5: Server pages get the palette

**Files:**
- Modify: `server/app/auth.py` (the HTML and inline CSS of `_page` only)
- Test: `server/tests/test_auth.py`

**Interfaces:** `_page(title, message, status_code)` keeps its signature and its text. Only the markup and CSS change.

- [ ] **Step 1: Write the failing test** `test_refusal_page_uses_board_palette`, using the same flow as `test_stranger_gets_friendly_403`. Assert:
  - `r.status_code == 403`;
  - `"#f8f1e3"` (cream), `"#fbc54b"` (mustard) and `"#1f2a37"` (ink) are all in `r.text`;
  - `"Use a different Google account"` is still in `r.text`.

- [ ] **Step 2: Run it to see it fail**

Run: `cd server && uv run pytest tests/test_auth.py -q`
Expected: 1 failed (no cream in the page), 13 passed.

- [ ] **Step 3: Restyle `_page`.**
  - Body: cream background, ink text, font stack `'Plus Jakarta Sans', system-ui, sans-serif`.
  - Content sits in a surface card with a 2px ink outline, radius 18px and a `6px 6px 0` ink shadow.
  - The `h1` is weight 800.
  - The link is the mustard pill with a 2px ink outline and a `3px 3px 0` ink shadow.
  - `escape()` stays on the title, and the message is left as is.

- [ ] **Step 4: Run the whole server suite**

Run: `cd server && uv run pytest -q`
Expected: 78 passed.

- [ ] **Step 5: Commit**

```bash
git add server/app/auth.py server/tests/test_auth.py
git commit -m "feat(server): refusal and sign-in error pages use the new palette"
```

### Task 6: Browser checks and screenshots for the owner

**Files:**
- Modify: `$E/style.mjs` (extend it; scratch, not committed)
- No repo files change, unless a check fails, in which case fix the CSS and commit with `fix(web): …`.

**Interfaces:** consumes the markup from Tasks 3–4.

- [ ] **Step 1: Extend `style.mjs`** with:
  - (g) **No sideways scroll at 360×740** (`document.documentElement.scrollWidth <= innerWidth`) on:
    - the board with an extra card titled with 200 `x` characters, assigned and overdue;
    - the open card dialog for that card;
    - `/settings`;
    - the sign-in page (a fresh context without the cookie).
  - (h) **The font is the bundled one:** after `await document.fonts.ready`, `document.fonts.check('800 20px "Plus Jakarta Sans"')` is true.
  - (i) **Focus is visible:**
    - Focus the first card with `locator.focus()` and press `Shift` so the browser shows the focus ring; its computed `outline-style` is `solid`.
    - The same check passes on the `.menu-button` and on a dialog input.
  - (j) **Screenshots** saved in `$E/shots/`:
    - `board-1280.png`; a board with 6 columns and a column with 12 cards (scrolling), at 1280;
    - `board-360.png`;
    - `dialog-1280.png`, `dialog-360.png`;
    - `settings-1280.png`;
    - `signin-1280.png`, `signin-360.png`.

- [ ] **Step 2: Run everything**

Run: `cd web && npm run build`, restart `serve.sh`, then `node $E/style.mjs && node $E/drag.mjs && node $E/phone.mjs`. Then run `cd server && uv run pytest -q` and `cd web && npm test -- --run`.
Expected:
- all browser checks pass, with `drag` 8/8 and `phone` 5/5;
- the server tests pass 78/78;
- the web tests pass 26/26.

- [ ] **Step 3: Look at every screenshot** (Read each PNG) and compare it against the mockup and Review Focus 1–5:
  - shadows aren't clipped on the scrolling column, on the last column, or on the bottom card;
  - the 6th column is teal again;
  - tags wrap at 360px;
  - the doodles don't cover anything.
  
  Fix anything wrong in CSS, rerun Step 2, and commit with `fix(web): …`. Record each visual finding in the ledger.

- [ ] **Step 4: Show the owner.** Push a screen to the visual companion with the screenshots: copy them into the session's `content/` folder and reference them from a new HTML file there, `final-look.html`, using the companion's `/files/` path (see the brainstorming skill's `visual-companion.md`). If the companion has stopped, restart it with the same `--project-dir`. Ask the owner for sign-off.

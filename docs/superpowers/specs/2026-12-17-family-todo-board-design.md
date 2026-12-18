# Family ToDo Board: Design

Date: 2026-12-17
Status: approved 2026-12-17

## Intent

A shared, Trello-style board for the family. Family members add to-do cards and
move them through stages as the work progresses. The stages are columns that the
family can change over time. It runs on the home Synology NAS, keeps its data in
one SQLite file, and is used mostly from phones, so it has to work well on a
small touchscreen as well as on a laptop.

## Goals

- One shared board with vertical columns, starting with **Backlog**, **In
  Progress** and **Done**. Admins can add, rename, reorder and remove columns.
- Cards with title, optional description, optional deadline, priority, an
  assignee picked from the family, and read-only "created by / created at".
- Cards grouped by priority within each column, with manual ordering inside a
  priority group.
- Sign-in with Google. Only email addresses on an allowed list in the database
  can get in. The list starts with `vovakats@gmail.com`, who is an admin.
- Changes show up on everyone's open board within a few seconds, without
  reloading.
- Runs as one container in Synology Container Manager at
  `https://todo.vova.synology.me`, reachable from home and from outside.

## Non-goals (not in this version)

- Archiving cards, recurring cards, checklists, labels, comments, attachments.
- Push notifications, and any email other than the deadline reminder (added
  2026-12-18; see `docs/DEPLOY.md` section 6).
- A screen for editing the priority list (it lives in the database; see Priority).
- More than one board.
- Offline use or a native mobile app.
- Card history or an audit log beyond "created by / created at" and the
  soft-delete stamp.
- Any screen for viewing or restoring deleted cards. They are kept in the
  database only; restoring one is a manual database change for now.

## Anti-goals (failure even if it "works")

- **Losing cards.** No card is ever removed from the database. Deleting a card
  only hides it (soft delete), and removing a column or a family member never
  deletes cards.
- **Silently overwriting someone's changes.** If two people edit the same card,
  the second save is refused rather than wiping the first.
- **Strangers getting in.** The board is reachable from the internet; nobody
  outside the allowed list may see or change anything.
- **Fiddly on phones.** If adding a card or moving it along is awkward on a
  phone, the family won't use it.
- **Hard to keep running on the NAS.** No extra services, no exotic setup.
  Updating is "replace the container."

## Constraints

- **Host:** Synology NAS with Container Manager (Docker), DSM reachable at
  `https://vova.synology.me` with a Let's Encrypt certificate. The NAS model and
  CPU architecture are not known; the image must build for both `linux/amd64`
  and `linux/arm64`.
- **Google sign-in rules:** Google only redirects back to `https://` addresses on
  a real public domain (no IP addresses, no `.local`), with `http://localhost`
  as the only exception (useful for development). Hence the
  `todo.vova.synology.me` address behind DSM's reverse proxy.
- **Database:** SQLite, one file on a mounted shared folder.
- **Reverse proxy:** DSM's built-in reverse proxy (nginx) sits in front of the
  app and terminates HTTPS. It buffers responses and times out idle connections
  (60 s by default), which matters for live updates (see Live updates).

## Approaches considered

1. **Python server + React board (chosen).** FastAPI serves a JSON API, Google
   sign-in through Authlib, and SQLite. The board is a React + TypeScript app
   (Vite) using a touch-friendly drag-and-drop library. It is built into static
   files and served by FastAPI from the same container. Chosen because the board
   is an interactive app (constrained drag and drop, phone dragging, live
   updates), which is React's strength, and the server reuses the FastAPI +
   Authlib Google sign-in pattern already used in the `therapist` and
   `DisasterAssistant` projects. It stays light on the NAS. Cost: two languages
   and a front-end build step, handled inside the Dockerfile.
2. **Next.js for everything.** One language (TypeScript), Auth.js for Google.
   Rejected: heavier on the NAS, the native SQLite module must be compiled for
   the NAS's CPU, and live updates are more awkward.
3. **Server-rendered Python with htmx.** Smallest, no front-end build. Rejected:
   priority-constrained drag and drop, smooth phone dragging and live updates
   are harder to build and less polished this way.

## Decisions

### Sign-in and family members

- Sign-in uses Google OpenID Connect with the scopes `openid email profile`,
  through Authlib's Starlette integration.
- A `members` table is the allowed list *and* the family list. Columns: `id`,
  `email` (unique, stored lower-case), `display_name`, `avatar_url`, `is_admin`,
  `active`, `created_at`, `last_login_at`.
- At sign-in, the Google email must be verified (`email_verified`) and match an
  active member (case-insensitive). Otherwise the user sees a friendly page:
  "This Google account (x@y) isn't on the family list. Ask an admin to add it."
- At each sign-in, `display_name` is updated from Google's first name
  (`given_name`), falling back to the full name and then to the email's local
  part. `avatar_url` is updated from Google's picture. Members who have never
  signed in show the email's local part. *(my call)*
- **Seeding:** on startup, if the `members` table is empty, the app inserts the
  address in the `INITIAL_ADMIN_EMAIL` environment variable as an active admin.
  The compose file sets it to `vovakats@gmail.com`. *(my call: keeps the address
  out of the code)*
- **Sessions:** signed, HttpOnly, Secure, SameSite=Lax cookie holding the member
  id. Sessions last 30 days since the last visit. On every request the server
  loads the member and rejects the session if the member is inactive. That is
  how removing a member signs them out everywhere.
- **Sign out:** a "Sign out" item in the header menu.
- **Removing a member** sets `active = false` (soft delete). Their cards, and
  cards they created or are assigned to, stay as they are and keep showing their
  name. Removed members disappear from the assignee dropdown. Re-adding the same
  email reactivates them.
- **Roles:**
  - Everyone: add, edit, move and delete cards.
  - Admins: also manage columns and the family list, and can make other members
    admins. The last active admin cannot be removed or lose admin rights.

### Admin settings page

- Visible to admins only, reached from the header menu.
- **Family members:** list (photo, name, email, admin flag, last sign-in); add by
  email; remove; toggle admin.
- Column management lives on the board itself (below), not on this page.

### Board and columns

- One board. Columns are shown side by side and scroll horizontally. On phones,
  each column is about 85% of the screen width, with snap scrolling so one
  column sits centered.
- `board_columns` table: `id`, `name`, `position`, `counts_as_done`. Seeded with
  Backlog, In Progress and Done (Done has `counts_as_done = true`).
- Admins see a menu on each column header: **Rename**, **Move left**, **Move
  right**, **Counts as done** (toggle), **Remove**. Also a "+ Add column" button
  after the last column. Dragging columns to reorder them is optional; the menu
  items are the minimum.
- **Removing a column** that still has cards opens a dialog: "Move its N cards
  to: [column ▾]" (N counts visible cards only). The cards move there, keep
  their priority, and go to the bottom of their priority groups in that column.
  Each moved card's version goes up by one. Soft-deleted cards in the removed
  column are moved to the same destination, so every card always points at an
  existing column; the column row itself is then deleted. *(my call)* The last
  remaining column cannot be removed.
- **Counts as done** exists only so the board knows which cards are finished and
  should not show as overdue. *(my call: with columns being changeable, the
  board can't otherwise know which one means "done")*

### Cards

| Field | Rules |
|---|---|
| Title | Required, single line, max 200 characters |
| Description | Optional, plain text, line breaks kept, max 5,000 characters |
| Deadline | Optional, a date with no time of day |
| Priority | Required, default Normal |
| Assignee | Optional ("Unassigned"); dropdown of active members |
| Column | Required |
| Created by | Set by the server from the signed-in member; read-only |
| Created at | Set by the server (UTC); shown in the viewer's local time; read-only |

- Also stored, not shown: `position` (order within its column and priority
  group), `updated_at`, `version`, `deleted_at` and `deleted_by`.
- **On the board**, a card shows: title, priority stripe on its left edge (plus
  the word "Urgent" on urgent cards), deadline (if any), and the assignee's photo
  or initials (or a dash when unassigned).
- **Overdue:** if the deadline is before today (by the viewer's local date) and
  the card's column does not count as done, the date shows in red.
- **Adding a card:** "+ Add card" at the bottom of each column opens the card
  dialog with that column preselected. Only the title is required. *(my call)*
- **Card dialog** (tap a card): edit title, description, deadline, priority,
  assignee and column. "Created by Name · date time" is shown read-only. A Delete
  button asks for confirmation.

### Card versions (no overwriting each other)

- Every card has an integer `version`, starting at 1. Every change to a card
  (edit in the dialog, drag, Column dropdown, priority change, delete, being
  moved by a column removal) increases it by one.
- Every change request from the browser carries the version the browser last
  saw. The server applies it only if that still matches the stored version,
  checked and bumped in the same transaction (`UPDATE ... WHERE id = ? AND
  version = ?`). Otherwise it changes nothing and answers HTTP 409.
- **In the card dialog**, a 409 shows: "Your version is outdated, please get
  the latest version before continuing." with a **Get latest version** button.
  The dialog keeps the person's unsaved text on screen until they press it, so
  they can copy anything they want to keep; pressing it loads the card's
  current values and version. *(my call on the button and keeping the text)*
- **Drags and the Column dropdown** also send the version. If it's stale (rare,
  since live updates keep the board fresh), the card snaps back, the same
  message shows briefly, and the board reloads. *(my call: moves count as
  changes too, so an editor's save after someone moved the card is refused)*
- If the card was deleted meanwhile, the dialog says "This card was deleted"
  instead.

### Deleting cards (soft delete)

- Deleting sets `deleted_at` (UTC) and `deleted_by` (member id) and bumps the
  version. The row stays in the database with all its fields.
- Deleted cards are excluded everywhere: the board, every API response, column
  card counts, and position calculations. Any request that targets a deleted
  card gets 404 (or the "This card was deleted" message in the dialog).
- Nothing in the app hard-deletes cards, including column removal and member
  removal.

### Priority

- `priorities` table: `id`, `name`, `rank`, `color`, `is_default`. Seeded:

  | Rank | Name | Stripe |
  |---|---|---|
  | 1 | Urgent | red |
  | 2 | High | orange |
  | 3 | Normal (default) | none |
  | 4 | Low | gray |

- No screen to edit priorities in this version. Adding one later is a database
  row (or an Alembic data migration). The UI must read priorities, names and
  colors from the database, never hard-code them.
- **Order within a column:** by priority rank (Urgent first), then by `position`.
- **Dragging:** a card can only be dropped within its own priority group, in the
  same column or another column. Dropping it among cards of a different priority
  puts it in the nearest slot of its own group. Priority changes only through
  the card dialog.
- **Moving via the Column dropdown:** the card goes to the bottom of its
  priority group in the new column.
- **Changing priority in the dialog:** the card goes to the bottom of its new
  priority group in the same column.
- Moves are done by the server in one transaction. The client sends the target
  column and the neighbor card it was dropped next to (or an index within the
  group), and the server works out the position. The numbering scheme is left to
  the builder.

### Live updates

- The server exposes a Server-Sent Events stream (`GET /api/events`). After any
  change (cards, columns, members) it sends a small "board changed" event to all
  connected clients. Clients then re-fetch the board, which is small.
- To get through DSM's nginx proxy: the stream sets `X-Accel-Buffering: no` and
  `Cache-Control: no-cache`, and sends a heartbeat comment every 25 seconds so
  the proxy's 60-second idle timeout never fires.
- Clients reconnect automatically, and re-fetch the board on reconnect and when
  the tab or app comes back into focus.
- The app runs a **single** server process (one uvicorn worker), so an in-memory
  broadcast is enough. This must be documented in the Dockerfile and compose
  file.

### API outline (builder may adjust shapes)

- Auth: `GET /auth/login`, `GET /auth/callback`, `POST /auth/logout`
- `GET /api/me`
- `GET /api/board`: columns, cards, priorities, and the members needed to
  render them (active members plus any inactive ones referenced by cards)
- Cards: `POST /api/cards`, `PATCH /api/cards/{id}`, `DELETE /api/cards/{id}`,
  `POST /api/cards/{id}/move`
- Columns (admin): `POST /api/columns`, `PATCH /api/columns/{id}`,
  `POST /api/columns/{id}/move`, `DELETE /api/columns/{id}?move_cards_to={id}`
- Members (admin): `GET/POST /api/members`, `PATCH/DELETE /api/members/{id}`
- `GET /api/events` (SSE)
- `PATCH`, `move` and `DELETE` on a card require the card's `version` and
  answer 409 when it's stale; successful card responses return the new
  version. `DELETE` is a soft delete.
- Every `/api` route requires a valid session; admin routes check `is_admin`.
  Unauthenticated API calls get 401 (the front end then shows the sign-in page).

### Security

- Mutating requests must be JSON (`Content-Type: application/json`). Together
  with SameSite=Lax cookies, this blocks cross-site form posts.
- The OAuth redirect URI is built from the `BASE_URL` setting, not from request
  headers, so it is always `https://todo.vova.synology.me/auth/callback` behind
  the proxy.
- Secrets come from environment variables only: `GOOGLE_CLIENT_ID`,
  `GOOGLE_CLIENT_SECRET`, `SESSION_SECRET`. They are kept in an `.env` file next
  to the compose file on the NAS and never committed.
- Other settings: `BASE_URL`, `INITIAL_ADMIN_EMAIL`, `DATABASE_PATH` (default
  `/data/todo.db`), `APP_NAME` (default "Family ToDo"; shown in the header and
  page title).

### Technology

- **Server:** Python 3.12, FastAPI, Authlib, SQLAlchemy 2, Alembic (migrations
  run automatically at container start), SQLite in WAL mode with foreign keys
  on.
- **Front end:** React + TypeScript, Vite, dnd-kit (sortable, with pointer and
  touch sensors; touch dragging starts after a short long-press so scrolling
  still works). Styling approach is the builder's choice.
- **Times:** timestamps stored in UTC, shown in the browser's local time.
  Deadlines stored as plain dates (`YYYY-MM-DD`).

### Deployment

- **Dockerfile** (multi-stage): Node stage builds the front end; Python slim
  stage runs uvicorn with one worker on port 8000 and serves the built files.
  Build for `linux/amd64` and `linux/arm64`.
- **docker-compose.yml** for a Container Manager "Project": one service, port
  8000 published on `127.0.0.1` only, so the app is reachable solely through
  DSM's HTTPS reverse proxy *(my call)*, volume
  `/volume1/docker/family-todo/data:/data`, environment from `.env`, restart
  policy `unless-stopped`.
- **Backups:** once a day the app writes a consistent snapshot
  (`VACUUM INTO`) to `/data/backups/`, keeping the last 14, so Hyper Backup
  always has a clean copy even while the live file is in use. *(my call)*
- **Setup guide** (`docs/DEPLOY.md`), click-by-click:
  1. **Google Cloud Console:** create a project; set up the consent screen
     (External); create an OAuth client of type "Web application" with redirect
     URIs `https://todo.vova.synology.me/auth/callback` and
     `http://localhost:8000/auth/callback`; publish the app to production.
     Basic sign-in scopes need no Google review. In "Testing" mode, every family
     member would also have to be listed as a test user.
  2. **DSM certificate:** make sure the Let's Encrypt certificate for
     `vova.synology.me` includes the wildcard (or `todo.vova.synology.me`).
  3. **DSM reverse proxy:** `https://todo.vova.synology.me:443` →
     `http://localhost:8000`, assigned that certificate.
     Fallback if the subdomain doesn't work: `https://vova.synology.me:8443`
     (plus a router port forward and matching Google redirect URI).
  4. **Container Manager:** create the shared folder, put the `.env` file in
     place, get the image onto the NAS (build on the NAS from the project
     folder, or build on the Mac with `docker buildx` and import), create the
     Project, start it.
  5. **Updating:** replace the image and restart the Project. Data and
     migrations carry over.
- **Local development:** server with auto-reload plus the Vite dev server
  (proxying `/api` and `/auth`), signing in with Google via the localhost
  redirect URI.

### Testing

- Server tests (pytest) for: allow-list sign-in (allowed, not allowed,
  unverified email, inactive member), session rejection after a member is
  removed, admin-only routes, card ordering (priority groups, drops across
  groups snapping to the own group, moves between columns, priority change
  going to the bottom), column removal moving cards (including soft-deleted
  ones), and the last-admin and last-column guards.
- Version checks: two saves from the same version, where the second gets 409 and
  changes nothing; stale drags and deletes are refused; every kind of change
  bumps the version.
- Soft delete: a deleted card stays in the database with `deleted_at` and
  `deleted_by` set, never appears in `/api/board`, and can't be edited or moved.
- The Google step itself is mocked in tests.
- Front-end test depth is the builder's call. The drag rules should be
  checked by hand on a phone before calling it done.

## Left to the builder

- Visual design: colors, fonts, spacing, icons, light/dark (within the stripe
  colors above).
- Exact API request/response shapes and the position-numbering scheme.
- How the image gets onto the NAS (build there vs. build on the Mac and import),
  as long as `DEPLOY.md` documents one path step by step.
- Whether columns can also be reordered by dragging.
- Linking URLs in descriptions.
- Front-end test tooling and depth.

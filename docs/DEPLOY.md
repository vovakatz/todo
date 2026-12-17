# Deploying Family ToDo to the Synology NAS

The board runs as one container in Container Manager. DSM's reverse proxy puts it
at `https://todo.vova.synology.me`. All data lives in one SQLite file in
`/volume1/docker/family-todo/data`.

## 1. Google sign-in key

You do this once. The same key works for the NAS and for local development.

1. Open <https://console.cloud.google.com/> and sign in with your Google account.
2. Click the project picker at the top → **New project**. Name it `Family ToDo` → **Create**,
   then make sure it's selected in the picker.
3. In the search bar, open **Google Auth Platform**. Click **Get started**.
   - **App information:** app name `Family ToDo`, user support email = your address → **Next**.
   - **Audience:** choose **External** → **Next**.
   - **Contact information:** your address → **Next**, accept the policy → **Create**.
4. In the left menu, open **Audience** and click **Publish app** → **Confirm**.
   The app only asks for name, email and photo, so Google doesn't need to review it.
   (If you leave it in "Testing", every family member must also be added there
   as a test user, on top of the family list in the app.)
5. In the left menu, open **Clients** → **Create client**.
   - **Application type:** Web application. **Name:** `Family ToDo`.
   - **Authorized redirect URIs** → **Add URI**, three times:
     - `https://todo.vova.synology.me/auth/callback` (the NAS)
     - `http://localhost:5173/auth/callback` (development with the Vite dev server)
     - `http://localhost:8000/auth/callback` (running the container on the Mac)
   - Click **Create**.
6. Copy the **Client ID** and **Client secret** shown in the dialog. They go into
   `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in your settings file
   (`server/.env` for development; `secrets.env` on the NAS, in section 5).
   Keep the secret private: don't paste it into chats or commit it.

## 2. Find out your NAS's processor type

The image has to match the NAS's processor.

1. In DSM, open **Control Panel → Info Center → General** and look at **CPU**.
   - Intel or AMD (for example "Intel Celeron J4125"): use **amd64**.
   - Realtek, Marvell or another ARM chip (for example "Realtek RTD1619B"): use **arm64**.
2. Make sure **Container Manager** is in **Package Center** and install it.
   If Package Center doesn't offer it, your model can't run containers.

## 3. A certificate that covers `todo.vova.synology.me`

1. On the Mac, run `nslookup todo.vova.synology.me` and `nslookup vova.synology.me`.
   Both should return the same address (Synology's DDNS answers for sub-names).
2. In DSM: **Control Panel → Security → Certificate**. Select the `vova.synology.me`
   certificate → **Action → Edit** (or **Add → Add a new certificate → Get a certificate
   from Let's Encrypt** if editing isn't offered). Tick **Include wildcard** if it's offered,
   or add `todo.vova.synology.me` under **Subject Alternative Name**. Save. DSM fetches the
   new certificate.

## 4. Reverse proxy: `https://todo.vova.synology.me` → the container

1. **Control Panel → Login Portal → Advanced → Reverse Proxy → Create**.
   - Description: `Family ToDo`
   - Source: protocol **HTTPS**, hostname `todo.vova.synology.me`, port **443**
   - Destination: protocol **HTTP**, hostname `localhost`, port **8000**
   - No custom headers are needed. Save.
2. **Control Panel → Security → Certificate → Settings**: next to
   `todo.vova.synology.me`, choose the certificate from section 3. Save.
3. Your router must forward TCP port **443** to the NAS. If you normally open DSM at
   `https://vova.synology.me:5001`, check that 443 is forwarded too.

**Fallback if the sub-name doesn't work:** use source hostname `vova.synology.me` and
port **8443** instead, forward TCP 8443 on the router, add
`https://vova.synology.me:8443/auth/callback` to the Google client's redirect URIs
(section 1), and set `BASE_URL: https://vova.synology.me:8443` in `docker-compose.yml`.

## 5. Install the app in Container Manager

1. On the Mac, in the project folder, build the image for your processor type (section 2):

   ```bash
   scripts/build-image.sh amd64   # or arm64
   ```

   This writes `family-todo-amd64.tar` (or `-arm64`).
2. In **File Station**, create the folder `docker/family-todo/data`. Container Manager
   creates the `docker` shared folder when it's installed.
3. Make a file named `secrets.env` with these three lines and upload it, together with
   `docker-compose.yml` from the project folder, into `docker/family-todo/`:

   ```
   GOOGLE_CLIENT_ID=<client ID from section 1>
   GOOGLE_CLIENT_SECRET=<client secret from section 1>
   SESSION_SECRET=<output of: python3 -c "import secrets; print(secrets.token_urlsafe(48))">
   ```

4. **Container Manager → Image → Add → Add from file**, and pick the `.tar` from step 1.
5. **Container Manager → Project → Create**:
   - Project name: `family-todo`
   - Path: `/docker/family-todo`
   - Source: **Use the existing docker-compose.yml** → **Next**. Skip the web portal
     settings → **Done**. The project starts.
6. Open `https://todo.vova.synology.me` and sign in with Google as vovakats@gmail.com.
   Add the rest of the family under **menu → Family members**.

## 6. Updating, backups and restoring a deleted card

**Updating:** build a new `.tar` (section 5, step 1) and import it (step 4); it replaces
`family-todo:latest`. Then in **Container Manager → Project → family-todo**, use
**Action → Stop**, then **Action → Build** to recreate the container from the new image.
The data folder and its database stay as they are, and any database changes run
automatically when the new version starts.

**Backups:** the app writes a clean copy of the database every day to
`docker/family-todo/data/backups/` and keeps the last 14. Include
`docker/family-todo/data` in a Hyper Backup task to keep copies off the NAS too.

**Restoring a deleted card:** deleted cards stay in the database, hidden. To bring
one back, open **Container Manager → Container → family-todo → Action → Open terminal**
(or SSH into the NAS and use `docker exec -it family-todo sh`), then:

```bash
# list deleted cards
python -c "import sqlite3; c=sqlite3.connect('/data/todo.db'); print(*c.execute('SELECT id, title, deleted_at FROM cards WHERE deleted_at IS NOT NULL'), sep='\n')"
# restore card 42
python -c "import sqlite3; c=sqlite3.connect('/data/todo.db'); c.execute('UPDATE cards SET deleted_at=NULL, deleted_by_id=NULL WHERE id=42'); c.commit()"
```

The restored card shows up again the next time anyone's board refreshes.

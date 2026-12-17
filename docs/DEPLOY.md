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
   `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in the `.env` file
   (`server/.env` for development; the NAS `.env` in section 5).
   Keep the secret private: don't paste it into chats or commit it.

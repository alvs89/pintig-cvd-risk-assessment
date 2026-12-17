# Prepare the private staging environment

Run from the repository root in a local terminal:

```powershell
.\.venv-backend\Scripts\python.exe scripts/setup_render_staging.py
```

The script writes `.env.render.staging` at the repository root. It generates
three independent 192-bit demonstration passwords and a 384-bit token secret,
preserves them on subsequent runs, and prompts for missing Supabase settings
without echo. If hidden input is unavailable it refuses insecure fallback.
Blank input leaves the field pending; exit code 2 means **do not import yet**.
It makes no network requests, resets, account changes, migrations, or deployments.
The file is ignored by Git and Docker and restricted to the current OS user.

The existing ignored `.env` contains a local database connection, not a Supabase
Session pooler, and no model-storage credentials. It is deliberately not reused.

## Manual inputs

1. Select the existing **staging** Supabase project. Use **Connect > Session
   pooler** and copy the URI with port 5432 and database `postgres`. Replace
   the password placeholder with your actual database password, URL-encoding
   reserved characters. The script sets the Psycopg driver and requires TLS.
   Never paste this URI in chat or in a shell command.
2. Copy the project HTTPS URL and publishable/legacy anon key from the dashboard
   project API settings/Connect dialog. Do not rotate these keys just because
   they are forgotten. Never use a secret/service-role key.
3. Supply the dedicated model-download Auth user's email and password. Confirm
   this user exists and can sign in, the bucket `pintig-models` is private, and
   SELECT RLS allows this identity to read only
   `questionnaire_rsf_500.rds.part000` and `questionnaire_rsf_500.rds.part001`.
4. Confirm the exact HTTPS origin shown for the new Render service. The prepared
   default is `https://pintig-staging.onrender.com`; change it if Render assigned
   a different hostname.

If a password is lost, stop and approve a reset separately before proceeding.
For the database, Supabase offers **Reset database password** in Connect or
**Database Settings > Database access > Password access**. A reset changes
credentials for every client using that database role; establish whether any
other service shares them first. After your approved reset, enter the new
password in the Session pooler URI using this script.

The model-download user's password is separate from the database password.
Find that exact identity under **Authentication > Users**. After separately
approving recovery, use its password recovery flow with an authorized mailbox
and a configured password-reset handler. A recovery link alone does not set a
new password. This app does not implement a Supabase Auth recovery handler;
do not direct recovery links to it. If that machine identity has no usable
recovery route, arrange an approved admin password update for the same user,
preserving its email/ID and RLS scope. Do not delete/recreate it or introduce
an admin key into Render. This script never performs recovery or resets.

## Import later without deploying

Only after setup reports no pending fields, open the file privately in your
editor. In the **new pintig-staging** Render service, use **Environment > Add
variable > Import from .env** and import/paste the file contents. These are
environment variables, not a Render Secret File. Select **Save only** if offered;
do not choose save/rebuild/deploy. If the creation screen only offers **Deploy
Web Service**, stop before that button. Keep Docker, `deployment-staging`, Free,
and `/readyz` as the health check. Leave the live service untouched.

Generated passwords are assigned respectively to `admin@pintig.demo`,
`worker@pintig.demo`, and `joel@pintig.demo`. Merely setting these variables does
not create accounts or update existing passwords. Bootstrap and fictional-data
seeding are separate later actions; no seed/bootstrap opt-ins are in this file.
Runtime environment is `production` to enforce the backend's strong-password
requirement even though the deployment is staging. PORT is supplied by Render.
No VITE secrets or model training is needed. Model paths match the Docker image;
the downloader reconstructs the existing frozen artifact and checks its hash.

Sources: [Render environment import and Save only](https://render.com/docs/configure-environment-variables),
[Supabase connections and password reset](https://supabase.com/docs/guides/database/connecting-to-postgres),
[Supabase Auth password recovery](https://supabase.com/docs/guides/auth/passwords).

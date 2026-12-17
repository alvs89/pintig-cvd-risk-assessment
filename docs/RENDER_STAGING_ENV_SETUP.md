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
2. Confirm the exact HTTPS origin shown for the new Render service. The prepared
   default is `https://pintig-staging.onrender.com`; change it if Render assigned
   a different hostname.

If a password is lost, stop and approve a reset separately before proceeding.
For the database, Supabase offers **Reset database password** in Connect or
**Database Settings > Database access > Password access**. A reset changes
credentials for every client using that database role; establish whether any
other service shares them first. After your approved reset, enter the new
password in the Session pooler URI using this script.

The temporary Free staging mode does not use a Supabase Auth model-download
identity or Storage key. Those credentials are intentionally omitted from the
Render env file; model provisioning is skipped while inference is disabled.

## Import later without deploying

Only after setup reports no pending fields, open the file privately in your
editor. In the existing **pintig-staging** Render service, use **Environment > Add
variable > Import from .env** and import/paste the file contents. These are
environment variables, not a Render Secret File. Select **Save only** if offered;
do not choose save/rebuild/deploy. If the creation screen only offers **Deploy
Web Service**, stop before that button. Keep Docker, `deployment-staging`, Free,
and `/readyz` as the health check. Leave the live service untouched.

The Free staging profile uses `PINTIG_INFERENCE_MODE=disabled` and
`PINTIG_ENABLE_FICTIONAL_BOOTSTRAP=1`. Startup applies database migrations and
creates only missing demo accounts; it does not create patient predictions,
load the model, or provision model files. The existing 25 fictional patients
and saved RSF results are transferred separately with the read-only-by-default
`backend.deployment.transfer_fictional_demo` tool after the first successful
startup. Existing accounts are never overwritten. Render supplies `PORT`.
Model Storage credentials are not required for this profile. Keep the model
artifact, its 27-predictor compatibility gate, and the full-inference mode intact
for a future appropriately sized environment.

Sources: [Render environment import and Save only](https://render.com/docs/configure-environment-variables),
[Supabase connections and password reset](https://supabase.com/docs/guides/database/connecting-to-postgres),
[Supabase Auth password recovery](https://supabase.com/docs/guides/auth/passwords).

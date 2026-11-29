# Build and deploy

## Project layout

- **Frontend:** React 19 + TypeScript + Vite in `frontend/`.
- **API:** FastAPI exposed by the Vercel Python function in `api/index.py`.
- **Database, Auth, and Storage:** Supabase Postgres, Supabase Auth, and a private Storage bucket.
- **Vercel Root Directory:** `.` (repository root).

## Vercel project settings

Use the **Other** framework preset, repository root as the Root Directory, and the checked-in `vercel.json`. The configuration builds `api/index.py` using `@vercel/python` and the Vite frontend using `@vercel/static-build`.

Add these server environment variables in Vercel:

```text
SUPABASE_URL=<Supabase project URL>
SUPABASE_ANON_KEY=<Supabase publishable/anon key>
SUPABASE_SERVICE_ROLE_KEY=<Supabase service-role/secret key>
SUPABASE_OWNER_EMAIL=<owner email>
SUPABASE_OWNER_PASSWORD=<strong owner password>
SUPABASE_STORAGE_BUCKET=harm-daily-needs
APP_TZ=Asia/Kolkata
CRON_SECRET=<random cron secret>
```

Do not expose `SUPABASE_SERVICE_ROLE_KEY` or owner credentials via `VITE_*` variables. The frontend and API share an origin and use the relative `/api` URL; no API origin variable is needed. The two `VITE_SUPABASE_*` entries in `.env.example` are safe publishable client credentials, but current authentication is handled by the API using HttpOnly cookies.

## Supabase setup

Apply `supabase/migrations/001_initial_schema.sql` in the Supabase SQL Editor before the first deployment. It creates the service-only JSONB document table, profile/role table and trigger, RLS policy, indexes, and private file bucket.

The backend creates the configured owner in Supabase Auth on first startup and seeds missing catalog items. Existing production records are not transferred automatically; import any required records before switching traffic.

Vercel Cron uses UTC schedules:

- Morning stock report: `30 1 * * *` (07:00 Asia/Kolkata)
- Milk list: `30 15 * * *` (21:00 Asia/Kolkata)
- Closing report: `30 17 * * *` (23:00 Asia/Kolkata)

Vercel sends the configured `CRON_SECRET` as a bearer token. Keep the Supabase Storage bucket private; uploads and downloads pass through the authenticated backend.

## Local checks

```powershell
npm ci
npm run typecheck
npm run build
py -m pip install -r backend\requirements.txt
py -m compileall -q backend api
```

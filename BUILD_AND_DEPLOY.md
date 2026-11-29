# Build and deploy

## Project layout

- **Frontend:** React 19 + TypeScript + Vite in `frontend/`.
- **API:** FastAPI service rooted at `backend/`.
- **Database, Auth, and Storage:** Supabase Postgres, Supabase Auth, and a private Storage bucket.
- **Vercel Project Root Directory:** `.` (repository root); the API and frontend are grouped as Vercel Services.

## Vercel project settings

Import the repository as **one Vercel project** from the repository root. In the import screen, choose the **Services** grouping option rather than importing `backend` or `frontend` as separate projects. Do not select the old root **Container** app. The checked-in `vercel.json` defines two services: the FastAPI backend and the Vite frontend. Both share one deployment and domain; `/api/*` goes to FastAPI and all other paths go to the frontend.

The backend service uses `backend/requirements.txt` and `server:app`. The frontend service uses the npm workspace in `frontend/`. The project-level environment variables below are available to the backend service.

Add these server environment variables in Vercel:

```text
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_ANON_KEY=<Supabase publishable/anon key>
SUPABASE_SERVICE_ROLE_KEY=<Supabase service-role/secret key>
SUPABASE_OWNER_EMAIL=<owner email>
SUPABASE_OWNER_PASSWORD=<strong owner password>
SUPABASE_STORAGE_BUCKET=harm-daily-needs
APP_TZ=Asia/Kolkata
CRON_SECRET=<random cron secret>
```

Use the project URL only; do not append `/rest/v1`.

Do not expose `SUPABASE_SERVICE_ROLE_KEY` or owner credentials via `VITE_*` variables. The frontend and API share an origin and use the relative `/api` URL; no API origin variable is needed. The frontend does not currently read `VITE_SUPABASE_URL` or `VITE_SUPABASE_ANON_KEY`; authentication is handled by the API using HttpOnly cookies, so those two example entries are optional and need not be added to Vercel.

## Supabase setup

Apply `supabase/migrations/001_initial_schema.sql` and `supabase/migrations/002_users_admin_role_access.sql` in order in the Supabase SQL Editor before deployment. The second migration grants only the backend `service_role` permission to read `public.users` for the super-admin role check; keep `SUPABASE_SERVICE_ROLE_KEY` server-only.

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
py -m compileall -q backend
```

# Build and deploy

## Project layout

- **Project type:** Full-stack React + Vite frontend with a FastAPI backend and MongoDB.
- **Root npm manifest:** `package.json` (npm workspace for `frontend/`).
- **Root npm lockfile:** `package-lock.json`.
- **Vercel Root Directory:** `.` (repository root).

## Local validation

Use Node.js `>=22.12.0 <25` and Python 3.13:

```powershell
npm ci
npm run build
python -m pip install -r backend/requirements.txt
python -m py_compile backend/serve_local.py
```

The Vite build output is `frontend/dist`. Start the combined FastAPI server with:

```powershell
npm start
```

It serves both the frontend and `/api` on the port provided by the environment (3000 locally).

## Vercel multi-project configuration

Vercel does not support the suggested `services` object or a container framework value in `vercel.json`. This repository is configured as two Vercel projects:

### Backend project

- **Root Directory:** `backend`
- **Framework preset:** Other
- **Builds:** `backend/vercel.json` packages `api/index.py` with `@vercel/python`
- Provide these environment variables:

```text
MONGO_URL=<your MongoDB Atlas connection URI>
DB_NAME=harm_daily_needs
HARM_ADMIN_USERNAME=<owner username>
HARM_ADMIN_PASSWORD=<strong owner password>
APP_TZ=Asia/Kolkata
CORS_ORIGINS=https://<frontend-project>.vercel.app
CRON_SECRET=<random cron secret>
SUPABASE_URL=<optional Supabase project URL>
SUPABASE_SERVICE_ROLE_KEY=<optional server-only Storage key>
SUPABASE_STORAGE_BUCKET=harm-daily-needs
SUPABASE_DATABASE_URL=<optional pooled PostgreSQL URL>
DATABASE_BACKEND=mongo
```

### Frontend project

- **Root Directory:** `frontend`
- **Framework preset:** Vite
- Set `VITE_API_BASE_URL=https://<backend-project>.vercel.app`

The frontend and backend normally use different origins. Configure CORS on the backend and keep the frontend project HTTPS. The backend sets its session cookie with `Secure; SameSite=None` on Vercel.

Vercel Cron invokes `/api/cron/morning-stock`, `/api/cron/milk-list`, and `/api/cron/closing-report` from the backend project.

## Supabase preparation

The repository includes a generic JSONB staging migration at [supabase/migrations/001_mongo_compat_schema.sql](../supabase/migrations/001_mongo_compat_schema.sql). Apply it from the Supabase SQL Editor, then set `MONGO_URL` and `SUPABASE_DATABASE_URL` and run:

```powershell
Set-Location backend
py migrate_to_supabase.py
```

When Supabase credentials are provided, uploaded product and print files use Supabase Storage automatically. `SUPABASE_DATABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` must remain server-only environment variables. Never add either value to a `VITE_*` variable or commit it to the repository.

## Deployment diagnostics

The missing-root-`package.json` error is addressed by the root workspace manifest and lockfile. If a deploy reports that file missing again, verify the backend and frontend Root Directories are `backend` and `frontend`, respectively.

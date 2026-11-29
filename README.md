# H.A.R.M DAILY NEEDS

Public storefront and owner dashboard for the H.A.R.M DAILY NEEDS retail store. The app combines a React 19 + Vite frontend, a FastAPI backend, and Supabase for Postgres, Auth, and private file storage. Vercel Services deploy the frontend and backend together as one project.

## Features

- Public storefront with product catalog, dairy and cool drinks, school kits, store information, reviews, and print/Xerox services.
- Owner dashboard with inventory, products, POS, reports, purchases, milk subscriptions, money transfers, and store settings.
- Cookie-based Supabase Auth email/password login with server-side owner-role authorization.
- Seed catalog with 55 products, including school and office supplies, dairy, flavored milk, soft drinks, juices, energy drinks, and water.

## Requirements

- Python 3.13 or newer
- Node.js 22.12 or newer
- A Supabase project

## Configure Supabase

Copy the example environment file and fill in the values from Supabase Project Settings → API:

```powershell
Copy-Item .env.example .env
```

Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_OWNER_EMAIL`, and `SUPABASE_OWNER_PASSWORD`. Keep the service-role key server-only; never set it in a `VITE_*` variable.

Apply [001_initial_schema.sql](./supabase/migrations/001_initial_schema.sql) in the Supabase SQL Editor. This creates the private JSONB document store, role profiles, Row Level Security policies, indexes, and private Storage bucket.

Existing production records are not automatically transferred. The app starts with the seeded catalog after Supabase is configured; import any business records you need before switching production traffic.

## Run locally

Install backend and frontend dependencies:

```powershell
py -m pip install -r backend\requirements.txt
npm ci
```

Apply the Supabase migration, then create `backend/.env` from `backend/env.example` and fill in the same Supabase values. Seed initial products and the owner account:

```powershell
Set-Location backend
py seed.py
```

Build and run the combined local site:

```powershell
Set-Location ..
npm run build
npm start
```

Open [http://localhost:3000](http://localhost:3000). Vite development mode runs with `npm run dev --workspace frontend`; it proxies `/api` to the local FastAPI server on port 8001.

## Deploy to Vercel

Import the repository from its root as one Vercel project. In the import screen, select the **Services** grouping option instead of importing the backend and frontend as separate projects. The checked-in `vercel.json` groups the FastAPI backend and Vite frontend into the same deployment and routes `/api/*` to FastAPI. Do not import the old root Container app.

Add the environment variables from `.env.example` in Project Settings → Environment Variables, excluding `VITE_SUPABASE_*` unless frontend code directly uses Supabase. `SUPABASE_SERVICE_ROLE_KEY` and owner credentials must be server-only. `vercel.json` also configures the daily Vercel Cron jobs. Set `CRON_SECRET` in Vercel so cron requests are authenticated.

The service-role backend accesses the private `harm_documents` table. Direct client access to the document store is blocked by RLS. Admin sign-in validates passwords with Supabase Auth (`auth.users`) and requires a matching `public.users` row with `role = 'super_admin'`. The configured owner bootstrap credentials create the Auth account; ensure its email and role are also present in `public.users`.

## Validation

```powershell
npm run typecheck
npm run build
py -m compileall -q backend
```

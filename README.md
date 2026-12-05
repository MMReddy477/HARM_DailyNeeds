# H.A.R.M DAILY NEEDS

Public storefront and owner dashboard for the H.A.R.M DAILY NEEDS retail store. The app combines a React 19 + Vite frontend, a FastAPI backend, and Supabase for Postgres, Auth, and private file storage. Vercel Services deploy the frontend and backend together as one project.

## Features

- Public storefront with product catalog, dairy and cool drinks, school kits, store information, reviews, and print/Xerox services.
- Owner dashboard with inventory, products, POS, reports, purchases, milk subscriptions, money transfers, and store settings. The dashboard shows selected-period financial KPIs, profit and loss, inventory health, collections, and quick actions. Billing, detailed stock management, and full analytics remain on their dedicated pages.
- Owner-only finance workspace with append-only expenses and reversals, a searchable/exportable transaction ledger, approval-based daily close, inventory alerts, and rule-based recommendations.
- Cookie-based Supabase Auth email/password login with server-side owner-role authorization.
- Seed catalog with 55 products, including school and office supplies, dairy, flavored milk, soft drinks, juices, energy drinks, and water.

The admin workspace uses a shared navy, white and teal theme across all tabs, forms, tables and popup controls. Light is the default for a new browser; a previously saved dark/light choice is preserved. The dashboard's compact banner combines the shop image, title, greeting, filters and account controls. The dashboard includes four financial KPIs, profit and loss, a sales target ring, payment collections, inventory health, outstanding balances, attention items, a sales/profit chart, five recent transactions and five bottom actions. It fits the tested 1440 x 900 desktop viewport without page scrolling; mobile/tablet layouts keep readable cards and normal scrolling. Sales and Inventory tables become labeled cards below 1024px, and dashboard transactions become cards on mobile so amounts remain visible. The EN / TE / HI selector switches dashboard/navigation labels and reporting dates immediately and persists locally. Business record names and free-text descriptions stay as entered. Other administrative forms retain their existing English labels. Missing costs and unallocated category expenses show profit unavailable; unrecorded customer and supplier balances are never shown as zero.

The purchase planner, under Purchases, uses configured reorder/safety and maximum stock levels. Quantities and a budget limit can be edited before opening a purchase draft; inventory changes only after the owner saves the purchase. Missing buying costs remain unavailable. The planner covers the loaded catalog, currently limited to 200 products.

The dashboard defaults to **Business only**, excluding records labeled `is_demo`. **Demo only**, **All records**, and data/calculation notes are available under **Settings → Dashboard display**. This browser preference persists separately from the earlier dashboard setting. A compact banner badge identifies demo records when included; current inventory is always the actual catalog. The repeatable importer `backend/seed_dashboard_demo.py` preserves existing records and stock. Its earlier import summary is in `docs/demo-data-import.json`. Do not run a new import to validate the UI.

The dashboard reads each of its five source collections once, concurrently, then separates the selected and comparison periods. In the recorded December 3 read-only check, backend calculation time changed from 2.627s to 0.832s with identical totals; browser/authentication time is excluded and network latency varies. Recent query results remain fresh in browser memory for 30 seconds to avoid repeated loading when switching tabs. Successful writes invalidate financial queries, and login/logout clears the query cache. Empty selected periods show actual zero sales rather than substituting demo or historical sales.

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

Apply the files in [supabase/migrations](./supabase/migrations) in numeric order in the Supabase SQL Editor. The later migrations add the admin role table, atomic POS and product-sale writes, and owner-role bootstrap permissions. These changes do not delete or rewrite existing business records.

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

The service-role backend accesses the private `harm_documents` table. Direct client access to the document store is blocked by RLS. Admin sign-in validates passwords with Supabase Auth (`auth.users`) and requires a matching `public.users` row with `role = 'super_admin'`. On startup, the configured owner credentials create or reconcile this role row. Apply all migrations before deploying the updated backend.

## Admin reporting scope

The compact dashboard exposes Daily, Weekly, Monthly and Custom filters, with one date range and category selection for period-based metrics. The reporting API also supports previous periods, quarters and years. All boundaries use Asia/Kolkata; custom ranges are limited to 366 days. Monthly ranges cover the full calendar month, including its final day; the banner displays both endpoints for monthly and custom ranges. Revenue and costs are derived from recorded transactions and POS bills; GST is shown separately. POS bills and manual product sales use Postgres functions so stock deductions and their corresponding financial records commit or roll back together.

Operating expenses are recorded as append-only INR-paise documents; corrections require a reasoned reversal. Expense totals are included in estimated net operating profit, and category-filtered operating profit is unavailable when shared expenses have not been allocated. Category profitability shows Stationery, Xerox, Gifts, Milk, Other where needed, and a separate shared/unallocated contribution; these reconcile with overall operating profit. The transaction ledger combines existing bills, sales, purchases, and expenses, with date/type/search filters and CSV/Excel export. Daily closing requires owner confirmation and preserves reopen/finalize audit events. Inventory policies include maximum/safety stock and supplier lead time; alerts are deduplicated and can be acknowledged. Rule-based recommendations display evidence and do not execute actions.

Profit and cash closing remain estimates, not finalized accounting. Existing records do not fully represent returns/refunds, milk wastage, supplier payments, bank settlements, owner movements, or branches. Collections recognize immediate invoice payments and explicitly linked customer-payment transactions on their payment dates, separately from revenue on the billing date. The live source currently has no verified customer-payment ledger, so customer dues remain Unavailable. No customer-payment writer or schema migration was added. Cash closing excludes demo records, keeps UPI separate, and requires a recorded opening balance; unknown payment methods never default to cash. Without an actual count, the dashboard displays Not counted. Alert generation includes stock, expiry, excess, dead-stock, and slow-moving conditions; supplier returns, milk leakage, and branch-level notifications are not represented. The application currently represents a single store. Dashboard and public data refresh by polling active queries; Supabase Realtime subscriptions are not configured. Configure `CRON_SECRET` in Vercel for the daily inventory alert reconciliation job.

## Validation

```powershell
npm run test --workspace frontend
npm run typecheck
npm run lint
npm run build
py -m compileall -q backend
Set-Location backend
py -m pytest -q
```

Install the Playwright test dependency with `npm install --prefix tests`, start the local app, then run desktop, tablet and mobile dashboard UI tests:

```powershell
Set-Location tests
$env:PW_BASE_URL = "http://127.0.0.1:3001"
$env:PW_PROJECTS = "desktop,tablet,mobile"
npx playwright test --config playwright.config.ts
```

The checked-in Playwright tests use controlled API fixtures to validate dashboard behavior, both themes, search, navigation, errors/retries, target calculations and responsive layouts. The compact layout is checked at 1366x768, 1440x900, 1536x864 and 1920x1080, plus 834px tablet and 390px mobile; a breakpoint sweep also checks 320, 360, 768, 1024, 1280 and 1920px. Screenshots and the QA summary are retained in `docs/qa/admin-dashboard`. Run `python inspect_dashboard.py` from `backend` for a separate read-only live Supabase revenue reconciliation and invoice-uniqueness check. It writes a sanitized result without customer details; it does not validate browser sign-in or create transactions.

The optional additive migration `006_financial_integrity_indexes.sql` adds invoice-number/idempotency uniqueness and date/status/product indexes. It has not been applied automatically. POS billing retries already reuse deterministic invoice IDs and the existing atomic RPC; migration 006 adds explicit database constraints. The broader relational business-isolation, staff-access, fractional-quantity, return/refund, balance and backup/restore work is separate from the three approved dashboard sections and remains pending. No database reset or record deletion was performed.

The web manifest and production service worker provide a PWA installation foundation. Business API responses and authenticated pages are not cached; offline navigation shows a static reconnect page. Billing requires a network connection. Android installation has not been device-tested.


## Compact dashboard validation - 5 December 2026

The current dashboard uses a 210px sidebar, 56px desktop header, four KPI cards, one quick-action row, and three compact panel rows. The header photograph and dashboard trend chart are removed; trends remain in Reports & Analytics. Desktop rows use available viewport space without zoom, transforms or clipping. Tablet/mobile layouts scroll naturally. Long transaction descriptions expand from their document references, and zero-count alerts are available under All alerts.

See [the QA report](docs/qa/admin-dashboard/compact-2026-12-05/QA.md) for screenshots, changed files, data-source limitations and validation results. Screenshots use controlled fixtures; the separate read-only Supabase audit validates saved financial records. No database schema, production records or deployment were changed for this dashboard update.

To run the API for read-only QA without startup owner/catalog/storage provisioning, run from backend:

```powershell
..\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8001 --lifespan off
```

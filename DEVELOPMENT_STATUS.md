# Current dashboard update - 5 December 2026

The compact dashboard update is documented in [QA.md](docs/qa/admin-dashboard/compact-2026-12-05/QA.md). This report supersedes the older dashboard/layout/test-count notes below. English, Telugu and Hindi dashboard localization is implemented. Current verification includes 78 backend tests, 14 frontend tests, 73 Playwright regressions (8 viewport-specific skips), and 1,514 read-only live Supabase reconciliation checks with no mismatches. The latest API was restarted without database-writing startup hooks. No schema changes, production financial writes or deployment were performed in this update.

Customer dues still require a verified customer-payment ledger. Expected drawer cash requires an opening balance and actual cash requires a recorded count; these states remain explicit. See the current report for limitations and screenshots. The database rollout notes below describe earlier work and were not repeated for this update.

---

# Development Status

## Implemented in this upgrade

- Owner bootstrap now reconciles the configured Supabase Auth user into `public.users` with the required `super_admin` role. Migration 004 grants the service role the required upsert privileges.
- POS stock changes, bill persistence, and transaction-ledger inserts execute in one Postgres RPC transaction. Stock and prices are revalidated under row locks, and sale costs are captured from the product record at checkout.
- Manual product sales also use a Postgres RPC to lock/revalidate inventory and persist the transaction atomically; repeating the same transaction ID does not deduct stock twice.
- Monthly overview buckets use calendar months rather than subtracting fixed 30-day intervals.
- Admin reporting supports today, yesterday, current/previous week, current/previous month, current/previous quarter, current year, and custom ranges up to 366 days. Reports include category filtering, tax-exclusive/inclusive revenue, recorded COGS, stock/expiry counts, pending print orders, and period-over-period changes. Gross/net profit and margins are unavailable when a transaction lacks a positive recorded direct cost; inventory cost valuation is unavailable if any stocked product lacks a recorded cost. Missing bill payment methods are reported under unknown collections instead of being assigned to cash.
- The admin shell now has grouped expandable navy navigation, mobile navigation, responsive ledger search, and persisted dark mode with gold accents.
- The dashboard is a compact business command center backed by existing API/database records (no synthetic dashboard fixtures): compact expandable Data Health, simultaneous selected-period sales/gross profit/expenses/net profit/margin/transaction metrics, daily/weekly/monthly performance above charts, hourly single-day reporting or compact summary bars, business-division revenue with category drill-down, recent ledger entries, inventory and collection summaries, notifications, and navigation to existing workflows. Profit values are explicitly unavailable where required costs are missing. KPI cards link to detailed reports and explain their calculations; screenshot-aligned Lucide icons sit beside labels. Detailed billing, inventory tables, and full reports remain on dedicated pages; POS checkout is unchanged.
- Owner-only finance screens record operating expenses in paise and correct them with append-only reversals; the searchable ledger supports date/type filters and CSV/Excel export.
- Daily closing provides a cash/profit estimate, owner-confirmed finalization, reopen reasons, and an audit history. Opening cash must be recorded and payment methods must be known before expected cash is calculated or a close is finalized. Missing transaction costs make closing profit unavailable rather than zero. Customer collections, supplier payments, refunds, owner movements, and bank settlements are still absent, so the cash close remains an operational estimate.
- Inventory policy inputs include max/safety stock and supplier lead time. Acknowledgement-ready alerts cover stock levels, expiry, excess, dead stock, and slow-moving items; alert conditions have stable per-product IDs to avoid duplicates.
- Rule-based recommendations expose evidence, suggested actions, and estimated impacts without automatically executing financial decisions.
- Reused the existing `harm_documents` store for new expense, closing, and alert collections; no database records were written during validation. A daily Vercel Cron is configured for inventory alert reconciliation.
- Fixed the live `/admin/overview` HTTP 500 caused by Supabase ISO timestamp strings being treated as `datetime` instances.
- Added Vitest, backend regression, and Playwright coverage for reporting periods, GST separation, category expense allocation, cash-close calculations, ledger no-double-counting/filters, stock-alert age guards, and responsive admin navigation/search.

## Not implemented / data not available

- Current records do not represent returns/refunds, milk wastage/leakage, purchase returns, supplier/customer balances or payments, owner movements, bank settlements, branches, inventory aging, or supplier-return workflows. Those figures remain unavailable rather than fabricated.
- Xerox/printing paper, toner, equipment, and utility costs are not captured as service costs. Such service-profit figures are unavailable unless direct costs are recorded. Sales targets and break-even thresholds are not configured.
- The top-level search still searches the financial ledger only; it is not a global catalog/customer/order search. Quick actions navigate to existing workflows and do not provide a unified create menu for unsupported operations. Pending purchase orders are not represented in the reorder planner, and inventory aging/dead-stock valuation lacks adequate historical data.
- Recent bill/ledger records do not consistently store a staff member; the dashboard identifies that attribution as unavailable. Supplier/customer payment ledgers, customer collections, refunds, returns, milk wastage, and Xerox consumable costing remain unimplemented because corresponding records are not available.
- Operating profit and daily closing are estimates, not finalized accounting. Manual revenue transactions and bills without payment methods are not treated as cash; expected cash and finalization are blocked until required payment and opening-cash inputs are recorded.
- The ledger unifies records currently present in bills, transactions, purchases, and expenses. Transaction detail/invoice drill-through, corrections/reversals for finalized sales and purchases, and non-financial stock-transfer history are not implemented.
- Alert generation currently covers stock, expiry, excess stock, dead stock, and slow-moving products. Milk leakage, supplier returns, and branch-specific alerts are unavailable. Reorder recommendations use configured safety stock, recent sales, inventory, and purchase records; supplier lead times are stored but not all recommendation inputs exist in historical data.
- Supabase Realtime subscriptions are not configured. Queries refresh on intervals or by explicit refresh; time-based inventory conditions use the configured daily cron and require `CRON_SECRET` in deployment.
- English/Telugu localization and live-database end-to-end automation are not present. Checked-in Playwright specs mock API responses and validate UI behavior; Python tests cover pure calculations without writing production records.
- The project is React + Vite with a FastAPI backend (not Next.js). Vercel uses the checked-in Services configuration.

## Database rollout

The configured Supabase project (`main` / Production) is reachable. The `public.users` table exists with RLS enabled, the service-role read policy is present, and the service role has the required table privileges. The existing `public.harm_documents` table also has RLS enabled.

Migrations 003 and 005 were applied through the Supabase SQL Editor; migration 004's service-role grant was also run successfully. Catalog checks confirm both RPC functions exist as security-invoker functions, are executable by `service_role`, and are not executable by `authenticated` or `anon`. Invalid-input PostgREST probes reached each function's validation guard and returned the expected errors before any writes. No real bill or sale was submitted against the Production database, so live stock/ledger persistence was deliberately not exercised.

The local FastAPI startup completed successfully and found no missing catalog products. Apply migrations 001 through 005 in numeric order when setting up a new project. Owner bootstrap remains unconfigured because `SUPABASE_OWNER_EMAIL` and `SUPABASE_OWNER_PASSWORD` are unset. No local PostgreSQL/Supabase CLI is installed.

## Verification

After the latest financial/dashboard changes, frontend TypeScript validation and production build passed, Vitest passed (3 tests), backend pytest passed (37 tests), and Playwright passed on desktop and mobile (13 passed, one desktop-only navigation check skipped on mobile). Playwright covers missing report fields, unavailable costs/valuation, period filters, mobile layout, and existing navigation. Lint completed with existing warnings, including a Fast Refresh warning for `DashboardHome.tsx`; the build reports the existing large-chunk warning. Python syntax checks reported no errors. No production finance records were written.

Migrations 003 and 005 and the migration 004 grant were already applied to the configured `main / Production` Supabase branch and their atomic RPC permissions were verified in the prior validation. No new SQL migration was needed for finance documents because the existing service-role `harm_documents` JSONB adapter stores new collections. Owner bootstrap remains unconfigured because `SUPABASE_OWNER_EMAIL` and `SUPABASE_OWNER_PASSWORD` are not set. Vercel cron execution and the new write workflows still require deployment configuration/controlled business testing; no code was pushed.

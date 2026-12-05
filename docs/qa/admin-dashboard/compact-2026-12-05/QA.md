# Compact H.A.R.M dashboard — 5 December 2026

Implemented in the existing React/Vite and FastAPI repository. Existing routes, sidebar navigation, authentication, billing flows and Supabase records are preserved. No database schema changes, production financial writes, reset, or deployment were performed.

## Result

- 210px sidebar, 56px desktop header, no decorative shop photograph.
- Daily, Weekly, Monthly and Custom controls; category and calendar range remain in the header. Asia/Kolkata boundaries and full calendar-month endpoints are preserved.
- One row of five quick actions, with New Bill emphasized in teal.
- Four KPIs: net sales excluding GST, operating profit, collections by payment date including GST, and customer dues as of the displayed date.
- Profit & Loss, compact target ring and daily cash closing in one row; category profitability, inventory/alerts and payment summary in the next row.
- Category contributions include Other and shared/unallocated expenses where necessary. Their sales and profit reconcile with the business total. Unknown cost/allocation makes the affected profit unavailable.
- Latest four ledger documents, with expandable descriptions and View All. Mixed-category bills retain their full document amounts; the category filter selects matching documents rather than splitting invoices.
- Stock, expiry and print-job status are current; cash closing is today's real business activity, independent of historical filters and demo reporting. Missing-sale-cost alerts follow the selected report period.
- Zero-count alerts are hidden from the main alert grid and remain accessible under All alerts. Charts remain in Reports & Analytics.
- Updated to the user's final exact-reference colour request: deep navy panels with cyan edges, glowing blue/green/purple/gold KPI cards, large icon tiles, mint profit rows, a purple-blue sidebar highlight, gold bag branding and two-decimal INR columns. Larger desktops use larger typography. Mobile keeps two KPI columns and scrolls naturally.

## Screenshots and layout evidence

These screenshots use controlled API fixtures to exercise populated financial tables, shared costs, alerts, and long transaction references. They are not production-data screenshots. No sample numbers are hard-coded into application components.

| Viewport | Screenshot | Page scrolling | Panel overflow |
| --- | --- | --- | --- |
| 1366 × 768 | [Desktop](desktop-1366x768.png) | None | None |
| 1440 × 900 | [Desktop](desktop-1440x900.png) | None | None |
| 1536 × 864 | [Desktop](desktop-1536x864.png) | None | None |
| 1920 × 1080 | [Desktop](desktop-1920x1080.png) | None | None |
| 834 × 1112 | [Tablet](tablet.png) | Natural vertical scrolling | No horizontal page scrolling |
| 390 × 844 | [Mobile](mobile.png) | Natural vertical scrolling | No horizontal page scrolling |

See [viewport measurements](viewport-audit.json), [Telugu](desktop-te.png), and [Hindi](desktop-hi.png). No browser zoom, CSS scale transforms or hidden/clipped panel content is used to fit the dashboard. Expandable details may open over the dashboard when requested.

## Data-source investigation

Read-only inspection reached the actual Supabase document store and the admin-role record. The source/permissions reads succeeded; the unavailable states were not caused by denied service-role reads.

| Figure | Root cause and result |
| --- | --- |
| Payments Collected | The running API predated the new response fields. Restarted it with the latest code; the current-period source confirms ₹0 collected. |
| UPI Collected Today | Same stale-response issue. The current real-business source confirms ₹0. |
| Customer Dues | No verified customer-payment ledger records are present. Remains **Unavailable**, with a source explanation. No balance was invented. |
| Expected Drawer Cash | No recorded opening cash balance. Remains **Unavailable**, with a link to Daily Closing. |
| Actual Cash / Difference | No actual cash count. Displays **Not counted**. |
| Supplier Dues | The existing source does not record a supplier-payment ledger. Remains **Unavailable**. |

The API was restarted using `--lifespan off` so startup owner/catalog/storage provisioning did not run. [API smoke checks](api-smoke.json) confirm the new fields are served. Anonymous auth, dashboard report, ledger and closing requests all returned **401**.

The application recognizes explicit, invoice-linked customer-payment records for read-side calculations; this update does not add a payment-entry workflow. Customer dues cannot be fully verified against a live customer-payment ledger until that source exists. See [source evidence](../data-source-investigation.json).

## Validation

- Production build and explicit TypeScript check: passed.
- Lint: zero errors, 11 existing warnings outside the new compact components/styles.
- Backend pytest: **78 passed**.
- Frontend Vitest: **14 passed**.
- Full Playwright regression: **73 passed, 8 viewport-specific skips, 0 failures**. Covers navigation/billing/expense refresh, filters, errors/retry, demo scope, cash states, translations, mobile layouts, and contrast across 23 existing admin tabs in both themes.
- Final reference-colour responsive/layout/contrast suite: **24 passed, 6 viewport-specific skips**, including the final purple-blue sidebar highlight, icon tiles, two-decimal amounts and corrected category-table spacing at 1536 × 864.
- Separate live Supabase read-only audit: **1,514 checks, zero mismatches** across saved invoices, GST, historical costs, expenses, category contributions and payment-date collections. [Financial audit](../financial-math-validation.json).
- Isolated credit-sale regression: a ₹50 credit invoice increases sales on day one; a ₹50 UPI receipt increases collections only on day two and reduces dues from ₹50 to ₹0. Drawer cash remains unchanged. This uses in-memory records; no live sale or receipt was created.

Results: [full browser regression](regression-results.json), [final desktop checks](final-desktop-results.json), [validation summary](validation.json).

The build retains the existing large JavaScript chunk warning. Browser tests use controlled API fixtures, and financial audits use read-only Supabase access. A live authenticated write-and-rollback accounting workflow was not performed; existing per-item tax-history/source limitations were not changed.

## Files changed for this dashboard work

| Files | Purpose |
| --- | --- |
| `frontend/src/pages/AdminDashboard.tsx` | Sidebar width, compact header, remove photograph/greeting, keep controls and routes |
| `frontend/src/components/admin/BusinessOverview.tsx` | Compact grid, four KPIs, shared filters, source notes, four recent documents |
| `frontend/src/components/admin/CompactOverviewPanels.tsx` | Category, target, inventory/alerts, payment and balance panels |
| `frontend/src/components/admin/compact-dashboard.css` | Viewport-aware layout, reference colours and icon tiles, large-screen typography and mobile stacking |
| `frontend/src/lib/dashboard.ts` | Consistent two-decimal INR formatting |
| `frontend/public/brand/harm-gold-bag.svg` | Code-native gold bag mark matching the reference |
| `frontend/src/lib/adminI18n.ts` | English/Telugu/Hindi dashboard labels |
| `frontend/src/lib/types.ts` | Collection, category and cash source metadata |
| `backend/lib/collections.py` | Separate sale-date revenue, payment-date collections and as-of credit dues |
| `backend/lib/profitability.py` | Decimal category contributions and explicit shared/unallocated expenses |
| `backend/routers/admin_ops.py` | Central dashboard aggregation, category metadata, source completeness |
| `backend/routers/admin_finance.py` | Current real-business drawer/UPI figures, ledger category metadata/filter |
| `backend/models/extras.py`, `backend/models/admin_finance.py` | Response fields and completeness states |
| `backend/audit_financial_math.py` | Read-only invoice/category/payment reconciliation |
| `backend/tests/test_category_profitability.py`, `backend/tests/test_financial_flow.py` | Contribution reconciliation, missing costs, shared reversals and credit receipt/drawer regression |
| `tests/e2e/admin-compact.spec.ts`, `admin-dashboard.spec.ts`, `admin-master.spec.ts`, `admin-short-desktop.spec.ts`, `admin-theme.spec.ts`, `admin-visual.spec.ts`, `admin-financial-sync.spec.ts` | Updated layout, responsive, auth, filters, navigation, contrast and financial refresh checks |
| `tests/fixtures/admin-dashboard.ts`, `tests/fixtures/representative-dashboard.ts` | Controlled source metadata and populated layout cases |
| `README.md`, `DEVELOPMENT_STATUS.md`, `docs/qa/admin-dashboard/…` | Current behavior, evidence, screenshots and remaining source limitations |

Earlier uncommitted repository changes were preserved. This list identifies the dashboard work and related verification; it does not claim ownership of every existing change in the working tree.

# «Оборот» Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A «Оборот» section in Aurum for tracking resale of goods (products, purchases/stock, sales, overview, monthly report, forecast), where purchases and sales create and update operations on the business account by themselves.

**Architecture:** New tables `turnover_settings`, `turnover_products`, `turnover_purchases`, `turnover_sales`. Purchases and sales keep FKs to the `transactions` they created, and those transactions carry `turnover_source`. A sync service (`turnover_service.py`) owns create/update/delete of the linked transactions. All statistics (`turnover_stats_service.py`) are computed on the fly. Frontend: a nested navigation item with sub-pages under `/turnover/*`.

**Tech Stack:** FastAPI + SQLAlchemy async + Alembic + Postgres; React + TypeScript + TanStack Query + recharts + Tailwind.

**Spec:** `docs/superpowers/specs/2026-12-05-business-turnover-design.md`

## Global Constraints

- No real user data (product names, sums, sellers) in code, tests, migrations or commits. Tests use made-up names (`Widget`, `WID`).
- Never delete existing comments (CLAUDE.md).
- UI in Russian and English (both dictionaries in `frontend/src/lib/i18n.ts`); mobile layout done in the same task as desktop.
- Commit messages: plain Russian, no model or session mentions.
- Every new user-owned table has `user_id` and goes through `scoped()` / `get_owned_or_404()`.
- Money: `Numeric(14, 2)`, always positive; direction comes from the transaction type.
- Alembic head before this work: `d8b2e6f4a1c3`.
- Version 1.4.0; entry in `UPDATES.md` (gitignored, local).

## Review Focus

1. Editing a paid purchase (adding delivery, changing date) updates the same transaction and never creates a second one → test in Task 2.
2. Switching a purchase from paid to «Оплачено раньше», or clearing its payment date, deletes its transaction → test in Task 2.
3. With no business account set, purchases and sales save without money and the overview reports it → tests in Tasks 2 and 5.
4. Selling a unit twice, or selling a unit that is lost or returned, is rejected (409) → test in Task 3.
5. Restoring a backup brings back the turnover rows together with their transaction links → test in Task 6.

---

### Task 1: Models, migration, settings and products API

**Files:**
- Create: `backend/app/models/turnover.py`, `backend/app/schemas/turnover.py`, `backend/app/services/turnover_service.py`, `backend/app/api/routes/turnover.py`, `backend/alembic/versions/e3a9c7d5b214_add_turnover.py`, `backend/tests/test_turnover.py`
- Modify: `backend/app/models/__init__.py` (register models), `backend/app/models/transaction.py` (add `turnover_source`), `backend/app/main.py` (include router)

**Interfaces:**
- Produces: models `TurnoverSettings`, `TurnoverProduct`, `TurnoverPurchase`, `TurnoverSale`; enums `PurchaseStatus` (`ordered, paid, in_transit, received, checking, in_stock, listed, sold, lost, returned`) and `SaleStatus` (`completed, returned`), stored as `native_enum=False` like `AccountType`; `Transaction.turnover_source: str | None` (`String(20)`: `purchase`/`refund`/`sale`/`sale_costs`).
- Produces: `async def get_settings(session, user_id) -> TurnoverSettings` (creates the row with defaults on first call) and `async def ensure_categories(session, settings, user_id) -> None`.
- Routes: `GET/PUT /api/turnover/settings`, `GET/POST /api/turnover/products`, `PATCH/DELETE /api/turnover/products/{id}`.

Columns:
- `turnover_settings`: `id, user_id (unique), business_account_id → accounts SET NULL, start_date date NULL, capital_goal Numeric default 100000, profit_profile_id → allocation_profiles SET NULL, purchase_category_id / sale_category_id / sale_costs_category_id / refund_category_id → categories SET NULL, forecast_unit_cost, forecast_sale_price, forecast_sale_costs (Numeric, default 0), forecast_delay_months int default 1, forecast_monthly_topup Numeric default 0`, timestamps.
- `turnover_products`: `id, user_id, name String(150), code_prefix String(20), planned_cost, planned_price (Numeric NULL)`, timestamps; unique `(user_id, code_prefix)`.
- `turnover_purchases`: `id, user_id, product_id → products RESTRICT, unit_code String(40) unique per user, seller String(150) NULL, ordered_date, paid_date, received_date, listed_date, write_off_date (date NULL), cost, delivery_cost, extra_cost (Numeric, last two default 0), status, paid_earlier bool default false, refund_amount Numeric NULL, refund_date NULL, notes Text NULL, payment_transaction_id / refund_transaction_id → transactions SET NULL`, timestamps.
- `turnover_sales`: `id, user_id, purchase_id → purchases CASCADE, sale_date, price, commission, buyer_delivery, other_costs (defaults 0), status, notes NULL, income_transaction_id / costs_transaction_id → transactions SET NULL`, timestamps.

- [ ] **Step 1: Write the failing tests** in `backend/tests/test_turnover.py`:
  - `test_settings_created_with_defaults`: `GET /turnover/settings` → 200, `capital_goal == "100000.00"`, `business_account_id is None`, `forecast_delay_months == 1`.
  - `test_saving_settings_creates_turnover_categories`: `PUT /turnover/settings` with a business account → the four category ids are set; `GET /categories` contains «Закупка товара» (expense), «Продажа товара» (income), «Расходы на продажу» (expense), «Возврат за товар» (income); a second PUT doesn't duplicate them.
  - `test_settings_reject_foreign_account`: another user's account id → 404.
  - `test_product_crud_and_next_code`: POST `{"name": "Widget", "code_prefix": "WID"}` → 201, `next_unit_code == "WID-001"`; PATCH name; DELETE → 204.
  - `test_duplicate_prefix_rejected`: second product with `WID` → 409.
  - `test_products_isolated_between_users`.
- [ ] **Step 2: Run** `pytest tests/test_turnover.py -q` → FAIL (404 on routes).
- [ ] **Step 3: Implement** models, the migration (`down_revision = 'd8b2e6f4a1c3'`, also adds `transactions.turnover_source`), schemas (`TurnoverSettingsRead/Update`, `ProductInput`, `ProductRead` with stats fields filled in Task 5, for now `next_unit_code: str`), service and routes. `next_unit_code` = prefix + `-` + 3-digit (count of that product's purchases + 1), like the Excel `COUNTIF`. Deleting a product that has purchases → 409.
- [ ] **Step 4: Run** `pytest tests/test_turnover.py -q` → PASS; `alembic upgrade head` on an empty DB works (the conftest does this).
- [ ] **Step 5: Commit** `Оборот: модели, миграция, настройки и товары`.

### Task 2: Purchases with linked payment and refund transactions

**Files:**
- Modify: `backend/app/services/turnover_service.py`, `backend/app/schemas/turnover.py`, `backend/app/api/routes/turnover.py`, `backend/tests/test_turnover.py`

**Interfaces:**
- Consumes: `get_settings`, `ensure_categories` (Task 1).
- Produces: `async def sync_purchase_money(session, purchase, settings) -> None`; `full_cost(purchase) -> Decimal` (= cost + delivery + extra). Routes `GET/POST /api/turnover/purchases`, `PATCH/DELETE /api/turnover/purchases/{id}`. `PurchaseRead` includes `product_name`, `full_cost`, `payment_transaction_id`, `refund_transaction_id`, `has_sale: bool`.

Sync rules (`sync_purchase_money`):
- Payment tx should exist ⇔ `paid_date` set AND not `paid_earlier` AND `settings.business_account_id` set. It is an EXPENSE: amount = `full_cost`, date = `paid_date`, category = `purchase_category_id`, description `Закупка <unit_code>`, `turnover_source="purchase"`. If it exists, update amount/date/category in place (account stays as it was, per the spec). If it shouldn't exist, delete it and null the FK.
- Refund tx: exists ⇔ `refund_amount > 0` AND `refund_date` AND a business account. INCOME, category `refund_category_id`, description `Возврат за <unit_code>`, `turnover_source="refund"`.
- Deleting a purchase deletes both transactions (and its sales via Task 3).

- [ ] **Step 1: Write the failing tests:**
  - `test_paid_purchase_creates_expense_on_business_account`: purchase cost 1000, delivery 0, paid_date 2026-11-07 → one EXPENSE 1000.00 on the business account dated 2026-11-07; `/accounts` balance −1000.
  - `test_adding_delivery_updates_same_transaction`: PATCH `delivery_cost=200` → same `payment_transaction_id`, amount 1200.00, still one turnover transaction.
  - `test_paid_earlier_creates_no_transaction` and `test_switching_to_paid_earlier_removes_transaction`.
  - `test_clearing_paid_date_removes_transaction`.
  - `test_without_business_account_purchase_saves_without_money`: no settings → 201, `payment_transaction_id is None`.
  - `test_refund_creates_income`: refund 300 on 2026-12-01 → INCOME 300 with `turnover_source == "refund"`.
  - `test_delete_purchase_removes_its_transactions`.
  - `test_unit_code_unique_per_user` → 409.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the schemas (`PurchaseInput` with all input columns; validation: `cost >= 0`, `refund_amount >= 0`), the service CRUD calling `sync_purchase_money` before commit, and the routes.
- [ ] **Step 4: Run** `pytest tests/test_turnover.py -q` → PASS.
- [ ] **Step 5: Commit** `Оборот: закупки и автоматические операции оплаты и возврата`.

### Task 3: Sales with linked income/costs transactions and purchase status

**Files:** same files as Task 2.

**Interfaces:**
- Produces: `async def sync_sale_money(session, sale, settings) -> None`; routes `GET/POST /api/turnover/sales`, `PATCH/DELETE /api/turnover/sales/{id}`. `SaleRead` includes `unit_code`, `product_name`, `full_cost`, `revenue`, `net_profit`, `margin: Decimal | None`.

Rules:
- Income tx ⇔ status `completed` AND a business account: INCOME = price, date = sale_date, `turnover_source="sale"`, description `Продажа <unit_code>`.
- Costs tx ⇔ commission + buyer_delivery + other_costs > 0 AND a business account (for both statuses): EXPENSE, `turnover_source="sale_costs"`, description `Расходы на продажу <unit_code>`.
- `completed` sale → purchase status `sold`; sale switched to `returned` or deleted → purchase status `in_stock`.
- Creating a `completed` sale for a purchase that already has a `completed` sale, or whose status is `lost`/`returned` → 409.
- `revenue` = price if completed else 0; `net_profit` = completed: price − costs − full_cost; returned: −costs. `margin` = net_profit / revenue when revenue > 0.

- [ ] **Step 1: Write the failing tests:** `test_completed_sale_creates_income_and_costs_and_marks_sold` (price 1700, commission 100 → INCOME 1700, EXPENSE 100, purchase status `sold`, `net_profit` = 1700 − 100 − full_cost); `test_sale_returned_removes_income_keeps_costs_and_restocks`; `test_second_completed_sale_of_same_unit_rejected`; `test_selling_lost_unit_rejected`; `test_delete_sale_restocks_and_removes_transactions`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `Оборот: продажи, операции дохода и расходов, статус закупки`.

### Task 4: Lock turnover transactions in the Transactions API

**Files:**
- Modify: `backend/app/schemas/transaction.py` (`TransactionRead.turnover_source: str | None = None`), `backend/app/api/routes/transactions.py` (`update_transaction`, `delete_transaction`), `backend/tests/test_turnover.py`

- [ ] **Step 1: Write the failing tests:** `test_turnover_transaction_amount_edit_is_409` (PATCH amount, date, account_id or type → 409, detail mentions «Оборот»); `test_turnover_transaction_note_and_category_editable` (PATCH notes → 200); `test_turnover_transaction_delete_is_409`; `test_transaction_read_exposes_turnover_source`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement:** in `update_transaction`, if `transaction.turnover_source` and any of `amount, date, account_id, transfer_account_id, type` is in `updates` → `HTTPException(409, "Эта операция создана в «Обороте» — меняйте её там")`; same 409 in `delete_transaction`.
- [ ] **Step 4: Run** the whole suite `pytest -q` → PASS (no regressions in `test_transactions.py`).
- [ ] **Step 5: Commit** `Операции из «Оборота» нельзя править и удалять в «Операциях»`.

### Task 5: Statistics: overview, products, monthly, forecast

**Files:**
- Create: `backend/app/services/turnover_stats_service.py`, `backend/tests/test_turnover_stats.py`
- Modify: `backend/app/schemas/turnover.py`, `backend/app/api/routes/turnover.py`

**Interfaces:**
- Routes: `GET /api/turnover/overview`, `GET /api/turnover/monthly`, `GET /api/turnover/forecast`; `GET /api/turnover/products` now fills per-product stats.
- Produces: `TurnoverOverview`, `TurnoverMonthRow`, `ForecastScenario`, `ProductRead` stats fields: `bought, in_transit, in_stock, sold, lost, returned (int), stock_value, revenue, profit, losses (Decimal)`.

Definitions (as in the Excel):
- Paid unit = `paid_date` set or `paid_earlier`. In transit = paid AND status ∈ {paid, in_transit}. In stock = status ∈ {received, checking, in_stock, listed}. Inventory value = Σ full_cost over in-transit + in-stock units.
- Write-off of a lost/returned unit = full_cost − refund_amount, booked in the month of `write_off_date`, otherwise `refund_date`, otherwise today.
- Net profit = Σ sale net_profit − Σ write-offs.
- Capital = business account balance (computed like `account_service._account_balances`, as of the date) + inventory value. `goal_progress` = capital / capital_goal.
- Overview fields: `capital, money, in_transit_value, in_stock_value, capital_goal, goal_progress, revenue, gross_profit, net_profit, avg_profit_per_unit, margin, bought, sold, in_transit, in_stock, lost_count, lost_cost, compensations, net_loss, this_month, prev_month` (each a `TurnoverMonthRow`), `profit_split: list[{account_name, percent, amount}]` (this month's net profit × the `profit_profile_id` profile's percent rules; empty when unset or when profit ≤ 0), `warnings: list[str]` (codes: `no_business_account`, `lost_without_date`, `sold_without_sale`, `paid_status_without_date`).
- Monthly rows from `start_date` (or the first purchase's month) to the current month: `month, bought_count, bought_sum, delivery_sum, received_count, sold_count, revenue, cogs, sale_costs, write_offs, net_profit, capital_end`. Inventory at month end counts units paid by then and not yet sold, written off or refunded by then.
- Forecast: three scenarios with sales/month = 1, 2, 3. Monthly simulation for up to 60 months: cash starts from the current business balance; at the start of each month cash += topup; sell min(N, units whose purchase month ≤ m − delay) at price − sale_costs; then buy units while cash ≥ unit_cost and the units bought this month < N; a month with bought < N counts as a shortage. The current inventory enters as already bought in month 0. Output per scenario: `sales_per_month, reach_month (date|None), months_to_goal, sales_to_goal, profit_to_goal, capital_12m, sold_12m, shortage_months_12m`.

- [ ] **Step 1: Write the failing tests:** `test_overview_capital_is_balance_plus_inventory`; `test_lost_unit_counts_as_loss_minus_compensation` (cost 3000, refund 1000 → `net_loss == -2000`); `test_overview_warns_without_business_account`; `test_product_stats_counts`; `test_monthly_rows_book_sale_in_sale_month`; `test_forecast_reaches_goal_and_orders_scenarios` (unit 1000, price 1500, delay 1, topup 1000, goal 10000 → scenario 3 reaches the goal no later than 2, and 2 no later than 1); `test_profit_split_uses_selected_profile` (percent profile 65/35, profit 1000 → 650/350).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** with pure functions over the loaded rows (load once per request; the period sizes are small).
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `Оборот: обзор, итоги по товарам, отчёт по месяцам, прогноз`.

### Task 6: Backup and restore

**Files:**
- Modify: `backend/app/schemas/backup.py` (`TransactionBackup.turnover_source: str | None = None`; new `TurnoverSettingsBackup`, `TurnoverProductBackup`, `TurnoverPurchaseBackup`, `TurnoverSaleBackup`; `BackupPayload` lists default to `[]`), `backend/app/services/backup_service.py` (export; validate references; restore after transactions; `_reset_sequence` for the 4 tables), `backend/tests/test_backup.py`

- [ ] **Step 1: Write the failing tests:** `test_backup_roundtrip_keeps_turnover_and_links` (export → restore → the purchase still points to a transaction with `turnover_source == "purchase"`, product stats unchanged); `test_old_backup_without_turnover_restores` (payload without the new keys → 200).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `pytest -q` → PASS.
- [ ] **Step 5: Commit** `Оборот в бэкапе и восстановлении`.

### Task 7: Frontend: API, navigation group, routes, layout

**Files:**
- Create: `frontend/src/api/turnover.ts`, `frontend/src/hooks/useTurnover.ts`, `frontend/src/components/turnover/TurnoverLayout.tsx`
- Modify: `frontend/src/types/index.ts`, `frontend/src/lib/navigation.ts` (`NavItem.children?: NavItem[]`; item `{ labelKey: "nav.turnover", to: "/turnover", icon: Package, children: [...] }` after `nav.allocation`), `frontend/src/components/layout/Sidebar.tsx` (render children indented under the parent when the sidebar is not collapsed; the parent is active only on exact `/turnover`), `frontend/src/components/layout/MobileTabBar.tsx` (the «Ещё» list shows only the parent), `frontend/src/App.tsx` (routes `/turnover`, `/turnover/purchases`, `/turnover/sales`, `/turnover/products`, `/turnover/monthly`, `/turnover/forecast`), `frontend/src/lib/i18n.ts`

- [ ] **Step 1:** Types mirroring the Task 1–5 schemas; API functions; hooks that invalidate `["turnover"]` and `["accounts"]`/`["transactions"]` after purchase and sale mutations.
- [ ] **Step 2:** `TurnoverLayout` = page title + a horizontal, scrollable tab strip (`lg:hidden`) of the 6 sub-pages + `<Outlet/>`-style children.
- [ ] **Step 3:** Placeholder pages render inside the layout; `npm run lint` → exit 0.
- [ ] **Step 4: Commit** `Оборот: пункт меню с подпунктами и каркас страниц`.

### Task 8: Frontend: Products, Purchases, Sales pages

**Files:**
- Create: `frontend/src/pages/turnover/{ProductsPage,PurchasesPage,SalesPage}.tsx`, `frontend/src/components/turnover/{ProductFormModal,PurchaseFormModal,SaleFormModal,PurchaseStatusBadge}.tsx`

- [ ] **Step 1:** Products: list with per-product stats (desktop table, cards under `sm`), add/edit/delete.
- [ ] **Step 2:** Purchases: filter by status group (all / in transit / in stock / sold / write-offs), list with unit code, product, status badge, full cost, a «💳 в Операциях» mark when linked; form with all fields; «Оплачено раньше» switch with the hint «деньги не спишутся»; the unit code is prefilled from `next_unit_code`; a refund block appears for `lost`/`returned`.
- [ ] **Step 3:** Sales: list with revenue/profit/margin; form picks a unit from purchases that can be sold; shows cost and profit live.
- [ ] **Step 4:** `npm run lint` → 0. **Commit** `Оборот: страницы товаров, закупок и продаж`.

### Task 9: Frontend: Overview (with settings), Monthly, Forecast

**Files:**
- Create: `frontend/src/pages/turnover/{OverviewPage,MonthlyPage,ForecastPage}.tsx`, `frontend/src/components/turnover/{TurnoverSettingsModal,CapitalGoalBar}.tsx`

- [ ] **Step 1:** Overview: `StatCard` rows (capital, money, in transit, in stock; revenue, gross/net profit, avg per unit, margin; counts; losses), the goal bar, this month vs last month, the profit split with a button to `/allocate?amount=<this month's net profit>`, warnings as a list, a «Настройки» button opening the settings modal (account, start date, goal, profit profile, forecast parameters).
- [ ] **Step 2:** Monthly: table (cards on mobile) + a recharts line chart of capital_end and a bar chart of net_profit.
- [ ] **Step 3:** Forecast: parameters (edit → PUT settings) + 3 scenario cards.
- [ ] **Step 4:** `npm run lint` → 0. **Commit** `Оборот: обзор, отчёт по месяцам и прогноз`.

### Task 10: Transactions UI, changelog

**Files:**
- Modify: the transaction list row and form components under `frontend/src/components/transactions/`, `frontend/src/types/index.ts`, `frontend/src/lib/i18n.ts`, `UPDATES.md`

- [ ] **Step 1:** A «Оборот» badge on rows with `turnover_source`; in the edit form, amount/date/account/type are disabled with the hint «меняется в Обороте»; delete is hidden.
- [ ] **Step 2:** If `/allocate` doesn't read `?amount=` yet, prefill the amount field from it.
- [ ] **Step 3:** `UPDATES.md` 1.4.0 entry; full backend `pytest -q` and `npm run lint` green.
- [ ] **Step 4: Commit** `Оборот: метка в операциях, версия 1.4.0`.

### After the plan (operations, not code)

Deploy the branch only with the user's OK. The user's Excel data goes in through a one-off script kept in the scratchpad, after a DB backup.

export type AccountType = "checking" | "savings" | "credit_card" | "cash" | "investment" | "other";
export type CategoryKind = "income" | "expense";
export type TransactionType = "income" | "expense" | "transfer";
export type RecurringFrequency = "weekly" | "monthly" | "yearly";

export interface Account {
  id: number;
  name: string;
  type: AccountType;
  currency: string;
  color: string | null;
  is_archived: boolean;
  /** Bank the account is held at (groups the Accounts page); null = none. */
  bank: string | null;
}

// The Accounts management page's shape — /api/accounts' own endpoints add a
// live `balance` (summed from transactions) that a nested Transaction.account
// never carries. Keep the two separate rather than making `balance` optional
// on `Account`, so a stray `tx.account.balance` read is a compile error, not
// a silent `undefined` at runtime.
export interface AccountWithBalance extends Account {
  balance: string;
  // Whether the balance counts toward the Accounts page's total (also an
  // Accounts-endpoint-only field, like `balance`).
  include_in_total: boolean;
}

export interface AccountInput {
  name: string;
  type: AccountType;
  include_in_total?: boolean;
  /** Blank or null = no bank (the server trims and stores NULL). */
  bank?: string | null;
}

export interface AdminUser {
  id: number;
  email: string;
  is_admin: boolean;
  is_active: boolean;
  is_premium: boolean;
  created_at: string;
  last_login_at: string | null;
  accounts_count: number;
  transactions_count: number;
  net_worth: string;
  currency: string;
  premium_until: string | null;
}

export interface Category {
  id: number;
  name: string;
  kind: CategoryKind;
  icon: string | null;
  color: string;
  sort_order: number;
  is_default: boolean;
  // Subcategory parent, one level deep only (a category whose own parent_id
  // is set can't itself have children — enforced backend-side).
  parent_id: number | null;
}

export interface CategoryInput {
  name: string;
  kind: CategoryKind;
  icon?: string | null;
  color: string;
  sort_order?: number;
  parent_id?: number | null;
}

// kind is fixed at creation on the backend (CategoryUpdate has no kind field).
export interface CategoryUpdateInput {
  name?: string;
  icon?: string | null;
  color?: string;
  sort_order?: number;
  parent_id?: number | null;
}

export interface Tag {
  id: number;
  name: string;
}

// One category's slice of a transaction whose amount is divided across
// several categories (one receipt, several kinds of goods) — see
// TransactionInput.splits. category is null when the split's category was
// since deleted; reading must still work even though creating/editing a
// split always requires a live category.
export interface TransactionSplit {
  id: number;
  category_id: number | null;
  category: Category | null;
  amount: string;
  note: string | null;
}

export interface TransactionSplitInput {
  category_id: number;
  amount: string;
  note?: string | null;
}

export interface Transaction {
  id: number;
  account_id: number;
  category_id: number | null;
  transfer_account_id: number | null;
  type: TransactionType;
  amount: string;
  description: string;
  merchant: string | null;
  notes: string | null;
  date: string;
  account: Account;
  category: Category | null;
  tags: Tag[];
  splits: TransactionSplit[];
  /** Set when «Оборот» created this row (a purchase, sale or refund owns
   * it): its amount, date, account and type are changed there, not here. */
  turnover_source?: TurnoverSource | null;
}

export type TurnoverSource = "purchase" | "refund" | "sale" | "sale_costs";

export interface TransactionPage {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
}

export interface TransactionInput {
  account_id: number;
  category_id: number | null;
  transfer_account_id: number | null;
  type: TransactionType;
  amount: string;
  description: string;
  merchant?: string | null;
  notes?: string | null;
  date: string;
  // Omitted -> tags untouched on update; sent (even as []) -> replaces the
  // full tag set. Always sent on create (defaults to []).
  tag_ids?: number[];
  // Omitted -> a normal single-category transaction (unchanged). 2+ entries
  // -> the amount is divided across categories instead, and category_id
  // above must then be null. On update, omitted leaves existing splits
  // untouched; sent (even as []) replaces the full split set.
  splits?: TransactionSplitInput[] | null;
}

export interface RecurringTransaction {
  id: number;
  account_id: number;
  account_name: string;
  category_id: number | null;
  category_name: string | null;
  category_color: string | null;
  category_icon: string | null;
  transfer_account_id: number | null;
  transfer_account_name: string | null;
  type: TransactionType;
  amount: string;
  description: string;
  merchant: string | null;
  notes: string | null;
  frequency: RecurringFrequency;
  anchor_date: string;
  last_posted_date: string | null;
  is_active: boolean;
  next_due_date: string;
  is_due: boolean;
  days_until_due: number;
}

export interface RecurringTransactionInput {
  account_id: number;
  category_id: number | null;
  transfer_account_id: number | null;
  type: TransactionType;
  amount: string;
  description: string;
  merchant?: string | null;
  frequency: RecurringFrequency;
  anchor_date: string;
}

// One subcategory's (or the parent's own direct, un-subcategorized) share
// of a CategoryBreakdownItem's total. Populated only when more than one
// distinct category fed the slice — a single-source category (the common
// case) leaves this off the parent item entirely.
export interface CategoryBreakdownChildItem {
  category_id: number;
  name: string;
  color: string;
  icon: string | null;
  amount: string;
}

export interface CategoryBreakdownItem {
  category_id: number | null;
  name: string;
  color: string;
  icon: string | null;
  amount: string;
  percent: number;
  children: CategoryBreakdownChildItem[];
}

export interface DashboardSummary {
  year: number;
  month: number;
  real_income: string;
  spent: string;
  net: string;
  transferred_out: string;
  spending_by_category: CategoryBreakdownItem[];
}

export type AssetClass = "investments" | "crypto" | "real_estate" | "vehicles" | "precious_metals" | "other";
export type NetWorthRange = "30d" | "90d" | "1y" | "5y" | "all";
export type CapitalRole = "income" | "neutral" | "drain";
export type RiskLevel = "low" | "medium" | "high";

export interface Asset {
  id: number;
  name: string;
  asset_class: AssetClass;
  currency: string;
  notes: string | null;
  capital_role: CapitalRole;
  monthly_cash_flow: string | null;
  risk_level: RiskLevel;
  current_value: string;
  as_of_date: string;
}

export interface AssetInput {
  name: string;
  asset_class: AssetClass;
  currency?: string;
  notes?: string | null;
  capital_role?: CapitalRole;
  monthly_cash_flow?: string | null;
  risk_level?: RiskLevel;
  value: string;
  as_of_date: string;
}

export interface AssetUpdateInput {
  name?: string;
  asset_class?: AssetClass;
  notes?: string | null;
  capital_role?: CapitalRole;
  monthly_cash_flow?: string | null;
  risk_level?: RiskLevel;
}

export interface AssetValuationInput {
  value: string;
  as_of_date: string;
}

export interface NetWorthPoint {
  date: string;
  value: string;
}

export interface NetWorthBreakdownItem {
  key: string;
  name: string;
  color: string;
  icon: string;
  amount: string;
  percent: number;
}

export interface CapitalRoleSummary {
  role: CapitalRole;
  label: string;
  color: string;
  total_value: string;
  monthly_cash_flow: string;
  count: number;
}

export interface RiskLevelItem {
  key: string;
  name: string;
  amount: string;
  percent: number;
}

export interface RiskLevelSummary {
  risk_level: RiskLevel;
  label: string;
  color: string;
  total_value: string;
  percent: number;
  items: RiskLevelItem[];
}

export interface NetWorthSummary {
  range: NetWorthRange;
  current: string;
  change_amount: string;
  change_percent: number | null;
  series: NetWorthPoint[];
  breakdown: NetWorthBreakdownItem[];
  capital_roles: CapitalRoleSummary[];
  risk_levels: RiskLevelSummary[];
}

export interface CategorySpendingPoint {
  year: number;
  month: number;
  amount: string;
}

export interface CategorySpendingReport {
  category_id: number;
  category_name: string;
  category_color: string;
  category_icon: string | null;
  start_date: string | null;
  end_date: string | null;
  total_amount: string;
  transaction_count: number;
  average_per_month: string;
  series: CategorySpendingPoint[];
}

export interface CashFlowPoint {
  year: number;
  month: number;
  income: string;
  expense: string;
  net: string;
}

export interface CashFlowResponse {
  start_date: string | null;
  end_date: string | null;
  points: CashFlowPoint[];
  total_income: string;
  total_expense: string;
  total_net: string;
}

export interface CategoryRankingChildItem {
  category_id: number;
  name: string;
  color: string;
  icon: string | null;
  amount: string;
}

export interface CategoryRankingItem {
  category_id: number;
  name: string;
  color: string;
  icon: string | null;
  amount: string;
  percent: number;
  transaction_count: number;
  children: CategoryRankingChildItem[];
}

export interface CategoryRankingReport {
  start_date: string | null;
  end_date: string | null;
  total_amount: string;
  items: CategoryRankingItem[];
}

export interface Goal {
  id: number;
  name: string;
  target_amount: string;
  target_date: string | null;
  current_amount: string;
  remaining: string;
  percent: number;
  is_reached: boolean;
}

export interface GoalInput {
  name: string;
  target_amount: string;
  target_date: string | null;
}

export interface GoalContributionInput {
  amount: string;
  date: string;
  note?: string | null;
}

export interface Budget {
  id: number;
  category_id: number;
  category_name: string;
  category_color: string;
  category_icon: string | null;
  monthly_limit: string;
  /** Share of the monthly income the limit is derived from; null = a fixed
   * amount. The server keeps monthly_limit in sync with it. */
  percent: string | null;
  /** Envelope account whose balance fills the bar; null = spending only. */
  account_id: number | null;
  account_name: string | null;
}

/** Send exactly one of monthly_limit (fixed) / percent (share of income). */
export interface BudgetInput {
  category_id: number;
  monthly_limit?: string;
  percent?: string;
  account_id?: number | null;
}

/** monthly_limit alone = fixed amount again; percent = follow the income. */
export interface BudgetUpdateInput {
  monthly_limit?: string;
  percent?: string | null;
  account_id: number | null;
}

export interface BudgetStatus {
  budget_id: number;
  category_id: number;
  category_name: string;
  category_color: string;
  category_icon: string | null;
  monthly_limit: string;
  spent: string;
  remaining: string;
  percent: number;
  is_over_budget: boolean;
  /** Envelope budgets only: the linked account and its balance at the end
   * of the viewed month. The bar fills from the balance when it is set. */
  account_id: number | null;
  account_name: string | null;
  account_balance: string | null;
  /** Share of the monthly income this limit comes from; null = fixed. */
  percent_of_income: string | null;
}

export interface BudgetStatusResponse {
  year: number;
  month: number;
  items: BudgetStatus[];
  /** The income summary: monthly income (null = not set) and the sum of all
   * budget limits. */
  monthly_income: string | null;
  planned_total: string;
  /** Fixed budgets come off the income first; percent budgets share the
   * rest (percent_base = income - fixed_total, >= 0; null without income). */
  fixed_total: string;
  percent_base: string | null;
}

/** How the business, cushion and life budgets get their shares: by hand,
 * by a preset, or toward a goal on the cushion's account. */
export type SavingsMode = "manual" | "no_cushion" | "has_cushion" | "goal";

/** Whole percents of what the fixed budgets leave; they add up to 100. */
export interface SavingsShares {
  business: number;
  cushion: number;
  life: number;
}

export interface SavingsPlanInput {
  mode: SavingsMode;
  business_budget_id: number | null;
  cushion_budget_id: number | null;
  life_budget_id: number | null;
  goal_amount: string | null;
  goal_date: string | null;
}

export interface SavingsPlan extends SavingsPlanInput {
  /** What the plan sets now; null in manual mode or while it is idle. */
  shares: SavingsShares | null;
  /** Balance of the cushion budget's account; null without one. */
  saved: string | null;
  /** Goal with a date: what the cushion needs a month. */
  monthly_to_cushion: string | null;
}

export interface AdviceItem {
  key: string;
  tone: "positive" | "neutral" | "warning";
  params: Record<string, string | number>;
}

export interface AdviceResponse {
  items: AdviceItem[];
}

export interface FinancialAlert {
  key: string;
  severity: string;
  params: Record<string, number>;
}

export type CryptoTransactionType = "buy" | "sell";

export interface CryptoPortfolio {
  id: number;
  name: string;
  color: string | null;
  is_archived: boolean;
}

export interface CryptoPortfolioInput {
  name: string;
  is_archived?: boolean;
}

export interface CryptoHolding {
  asset_id: number;
  portfolio_id: number;
  coingecko_id: string;
  symbol: string;
  name: string;
  thumb_url: string | null;
  // Both derived from the buy/sell log (see CryptoTransaction) — never
  // edited directly.
  quantity: string;
  avg_buy_price: string | null;
  // Cached from the last successful CoinGecko sync — null means "added but
  // never priced yet" (CoinGecko was unreachable right at creation),
  // distinct from a real zero.
  current_price: string | null;
  price_change_1h: string | null;
  price_change_24h: string | null;
  price_change_7d: string | null;
  price_change_30d: string | null;
  // Stands in for "all time" on the Best/Worst Performer stat — CoinGecko's
  // free tier caps historical lookback at 365 days regardless.
  price_change_1y: string | null;
  value: string | null;
  cost_basis: string | null;
  profit_loss: string | null;
  profit_loss_percent: number | null;
}

export interface CryptoHoldingCreateInput {
  // Omit to file the coin under the default portfolio (auto-created if
  // none exists yet — see services/crypto_service.py's
  // get_or_create_default_portfolio).
  portfolio_id?: number | null;
  coingecko_id: string;
  symbol: string;
  name: string;
  thumb_url?: string | null;
  // A holding always starts with its first buy.
  quantity: string;
  price_per_unit: string;
  date: string;
  note?: string | null;
}

export interface CryptoTransaction {
  id: number;
  asset_id: number;
  type: CryptoTransactionType;
  quantity: string;
  price_per_unit: string;
  date: string;
  note: string | null;
}

export interface CryptoTransactionInput {
  type: CryptoTransactionType;
  quantity: string;
  price_per_unit: string;
  date: string;
  note?: string | null;
}

export interface CryptoSyncResult {
  synced: boolean;
  last_synced_at: string | null;
  error_key: "unreachable" | null;
  holdings: CryptoHolding[];
}

export interface CryptoSearchResult {
  coingecko_id: string;
  symbol: string;
  name: string;
  thumb_url: string | null;
}

// Real 90-day % price change per coin, fetched on demand only while the
// 90d range is selected — see services/crypto_service.py's
// get_90d_performance for why this can't ride along with the regular sync.
export interface CryptoPerformancePoint {
  asset_id: number;
  price_change_percent: number | null;
}

export interface CryptoPerformanceResponse {
  items: CryptoPerformancePoint[];
}

// No "24h" — the price history is only as dense as the sync cadence (see
// services/crypto_service.py's AUTO_REFRESH_INTERVAL), so a 24h chart would
// be one or two points, not a smooth intraday line.
export type CryptoRange = "7d" | "30d" | "90d" | "all";

export interface CryptoHistoryPoint {
  date: string;
  value: string;
}

export interface CryptoHistoryResponse {
  range: CryptoRange;
  current: string;
  change_amount: string;
  change_percent: number | null;
  series: CryptoHistoryPoint[];
}

export interface AppSettings {
  currency: string;
  negative_cash_flow_threshold_months: number;
  net_worth_decline_threshold_months: number;
  risky_allocation_threshold_percent: number;
  idle_cash_threshold_amount: string;
  idle_cash_threshold_days: number;
  /** Regular monthly income; percent budgets derive their limit from it. */
  monthly_income: string | null;
}

/** Quick entry from an iPhone shortcut (Settings → «Быстрая запись»). */
export interface QuickEntryStatus {
  has_token: boolean;
  /** Fallback account for names never seen before; null = first checking. */
  quick_account_id: number | null;
}

export interface HealthStatus {
  status: string;
  version: string;
}


// --- Income allocation (see backend services/allocation_service.py) ---

/** plan_fill — top envelopes up to their monthly plan in priority order;
 * percent — give each envelope a fixed share of the amount. */
export type AllocationKind = "plan_fill" | "percent";

export interface AllocationRule {
  id: number;
  account_id: number;
  account_name: string;
  goal_id: number | null;
  goal_name: string | null;
  amount: string | null;
  percent: string | null;
  sort_order: number;
  /** plan_fill: the plan is the budget linked to this account. */
  amount_from_budget: boolean;
}

/** One account's share of the leftover after every rule. */
export interface AllocationRemainderShare {
  account_id: number;
  account_name: string;
  percent: string;
}

export interface AllocationProfile {
  id: number;
  name: string;
  kind: AllocationKind;
  /** The account of a single 100% share; null with no shares or several. */
  remainder_account_id: number | null;
  sort_order: number;
  rules: AllocationRule[];
  /** How the leftover is split; percents add up to 100. Empty = stays on the source. */
  remainder_shares: AllocationRemainderShare[];
}

export interface AllocationRuleInput {
  account_id: number;
  goal_id: number | null;
  amount: string | null;
  percent: string | null;
  /** plan_fill: take the plan from the account's budget (amount may be null). */
  amount_from_budget?: boolean;
}

/** Rule priority is the array order — the first rule is filled first. */
export interface AllocationProfileInput {
  name: string;
  kind: AllocationKind;
  remainder_account_id: number | null;
  rules: AllocationRuleInput[];
  /** Takes precedence over remainder_account_id; percents must add up to 100. */
  remainder_shares?: Array<{ account_id: number; percent: string }>;
}

export interface AllocationPreviewLine {
  account_id: number;
  account_name: string;
  goal_id: number | null;
  planned: string | null;
  percent: string | null;
  /** Net transfers into the account this month (in minus out). */
  already: string;
  /** plan_fill, account with a budget only (else null): spent in the budget's category this month — as on the budget page. */
  spent: string | null;
  /** plan_fill, account with a budget only (else null): the account's balance at the end of the month. */
  balance: string | null;
  /** What counts toward the plan: spent + balance with a budget, `already` without. */
  covered: string;
  /** Total for this line, `surplus` included. */
  suggested: string;
  /** This account's share of the leftover, already inside `suggested`. */
  surplus: string;
  /** Archived after the profile was saved — gets nothing until the rule is changed. */
  account_archived: boolean;
  /** plan_fill: `planned` is the account's budget, not the rule's own amount. */
  planned_from_budget: boolean;
}

export interface AllocationPreview {
  profile_id: number;
  kind: AllocationKind;
  amount: string;
  lines: AllocationPreviewLine[];
  /** The leftover split by the profile's shares; `in_rules` lines are inside a rule line already. */
  remainder_lines: Array<{
    account_id: number;
    account_name: string;
    percent: string;
    amount: string;
    in_rules: boolean;
  }>;
  /** Sum of the remainder lines that get rows of their own. */
  remainder: string;
  unallocated: string;
}

export interface AllocationApplyInput {
  source_account_id: number;
  date: string;
  note: string | null;
  lines: Array<{ account_id: number; amount: string; goal_id: number | null }>;
}

export interface AllocationApplyResult {
  transfers_created: number;
  contributions_created: number;
}

// ---- «Оборот» (resale bookkeeping) — mirrors backend/app/schemas/turnover.py ----

export type PurchaseStatus =
  | "ordered"
  | "paid"
  | "in_transit"
  | "received"
  | "checking"
  | "in_stock"
  | "listed"
  | "sold"
  | "lost"
  | "returned";
export type SaleStatus = "completed" | "returned";

export interface TurnoverSettings {
  business_account_id: number | null;
  start_date: string | null;
  capital_goal: string;
  profit_profile_id: number | null;
  purchase_category_id: number | null;
  sale_category_id: number | null;
  sale_costs_category_id: number | null;
  refund_category_id: number | null;
  forecast_unit_cost: string;
  forecast_sale_price: string;
  forecast_sale_costs: string;
  forecast_delay_months: number;
  forecast_monthly_topup: string;
}

export type TurnoverSettingsInput = Partial<
  Pick<
    TurnoverSettings,
    | "business_account_id"
    | "start_date"
    | "capital_goal"
    | "profit_profile_id"
    | "forecast_unit_cost"
    | "forecast_sale_price"
    | "forecast_sale_costs"
    | "forecast_delay_months"
    | "forecast_monthly_topup"
  >
>;

export interface TurnoverProduct {
  id: number;
  name: string;
  code_prefix: string;
  planned_cost: string | null;
  planned_price: string | null;
  /** Clothing units have a size, shown in the unit card. */
  is_clothing: boolean;
  next_unit_code: string;
  bought: number;
  in_transit: number;
  in_stock: number;
  sold: number;
  lost: number;
  returned: number;
  stock_value: string;
  revenue: string;
  profit: string;
  losses: string;
}

export interface TurnoverProductInput {
  name: string;
  code_prefix: string;
  planned_cost: string | null;
  planned_price: string | null;
  is_clothing: boolean;
}

export interface TurnoverPurchase {
  id: number;
  product_id: number;
  product_name: string;
  unit_code: string;
  seller: string | null;
  ordered_date: string | null;
  paid_date: string | null;
  received_date: string | null;
  listed_date: string | null;
  write_off_date: string | null;
  cost: string;
  delivery_cost: string;
  extra_cost: string;
  full_cost: string;
  status: PurchaseStatus;
  paid_earlier: boolean;
  refund_amount: string | null;
  refund_date: string | null;
  notes: string | null;
  payment_transaction_id: number | null;
  refund_transaction_id: number | null;
  has_sale: boolean;
  /** Clothing size; only meaningful when product_is_clothing. */
  size: string | null;
  /** Informational: stock and stats still count one row as one unit. */
  quantity: number;
  /** Where the unit was bought; http(s) only. */
  supplier_url: string | null;
  product_is_clothing: boolean;
  /** Oldest first; each image comes from GET /turnover/photos/{id}. */
  photo_ids: number[];
}

export type TurnoverPurchaseInput = Omit<
  TurnoverPurchase,
  | "id"
  | "product_name"
  | "full_cost"
  | "payment_transaction_id"
  | "refund_transaction_id"
  | "has_sale"
  | "product_is_clothing"
  | "photo_ids"
>;

export type TurnoverPhotoContentType = "image/jpeg" | "image/png" | "image/webp";

export interface TurnoverPhotoInput {
  content_type: TurnoverPhotoContentType;
  /** Image bytes, base64-encoded. */
  data: string;
}

export interface TurnoverSale {
  id: number;
  purchase_id: number;
  unit_code: string;
  product_name: string;
  sale_date: string;
  price: string;
  commission: string;
  buyer_delivery: string;
  other_costs: string;
  status: SaleStatus;
  notes: string | null;
  full_cost: string;
  revenue: string;
  net_profit: string;
  margin: string | null;
  income_transaction_id: number | null;
  costs_transaction_id: number | null;
}

export interface TurnoverSaleInput {
  purchase_id: number;
  sale_date: string;
  price: string;
  commission: string;
  buyer_delivery: string;
  other_costs: string;
  status: SaleStatus;
  notes: string | null;
}

export interface TurnoverMonthRow {
  month: string;
  bought_count: number;
  bought_sum: string;
  delivery_sum: string;
  received_count: number;
  sold_count: number;
  revenue: string;
  cogs: string;
  sale_costs: string;
  write_offs: string;
  net_profit: string;
  capital_end: string;
}

export type TurnoverWarning = "no_business_account" | "lost_without_date" | "sold_without_sale" | "paid_status_without_date";

export interface TurnoverOverview {
  as_of: string;
  capital: string;
  money: string;
  in_transit_value: string;
  in_stock_value: string;
  capital_goal: string;
  goal_progress: string;
  revenue: string;
  gross_profit: string;
  net_profit: string;
  avg_profit_per_unit: string | null;
  margin: string | null;
  bought: number;
  sold: number;
  in_transit: number;
  in_stock: number;
  lost_count: number;
  lost_cost: string;
  compensations: string;
  net_loss: string;
  this_month: TurnoverMonthRow;
  prev_month: TurnoverMonthRow;
  profit_split: { account_id: number; account_name: string; percent: string; amount: string }[];
  warnings: TurnoverWarning[];
}

export interface TurnoverForecastScenario {
  sales_per_month: number;
  reach_month: string | null;
  months_to_goal: number | null;
  sales_to_goal: number | null;
  profit_to_goal: string | null;
  capital_12m: string;
  sold_12m: number;
  shortage_months_12m: number;
}

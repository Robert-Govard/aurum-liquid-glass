import {
  Activity,
  ArrowLeftRight,
  Calculator,
  Coins,
  Flag,
  Layers,
  Lightbulb,
  LayoutDashboard,
  Package,
  PieChart,
  Repeat,
  Settings,
  Split,
  ShieldCheck,
  Tags,
  Target,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";

import type { TranslationKey } from "@/lib/i18n";

export interface NavItem {
  labelKey: TranslationKey;
  to: string;
  icon: LucideIcon;
  disabled?: boolean;
  // Only rendered in Sidebar.tsx/MobileTabBar.tsx when the current user's
  // is_admin is true — both filter NAV_ITEMS on this before rendering.
  adminOnly?: boolean;
  // Shown with a lock badge (not hidden) in Sidebar.tsx/MobileTabBar.tsx
  // when the current user's is_premium is false — the item stays
  // clickable either way; the destination page itself renders
  // <PremiumRequired /> instead of its normal content (see
  // components/premium/PremiumRequired.tsx).
  premiumOnly?: boolean;
  // Shorter label for the mobile bottom tab bar, where each tab is ~60px
  // wide — falls back to labelKey when absent.
  tabLabelKey?: TranslationKey;
  // Sub-pages shown indented under this item in the desktop sidebar. On
  // mobile only the parent appears (in «Ещё»); the section's own layout
  // shows its sub-pages as tabs instead.
  children?: NavItem[];
}

/** «Оборот» sub-pages — also the tab strip inside the section
 * (components/turnover/TurnoverLayout.tsx). */
export const TURNOVER_NAV_ITEMS: NavItem[] = [
  { labelKey: "nav.turnoverOverview", to: "/turnover", icon: LayoutDashboard },
  { labelKey: "nav.turnoverPurchases", to: "/turnover/purchases", icon: Package },
  { labelKey: "nav.turnoverSales", to: "/turnover/sales", icon: ArrowLeftRight },
  { labelKey: "nav.turnoverProducts", to: "/turnover/products", icon: Tags },
  { labelKey: "nav.turnoverMonthly", to: "/turnover/monthly", icon: PieChart },
  { labelKey: "nav.turnoverForecast", to: "/turnover/forecast", icon: TrendingUp },
];

export const NAV_ITEMS: NavItem[] = [
  { labelKey: "nav.dashboard", to: "/", icon: LayoutDashboard },
  { labelKey: "nav.netWorth", to: "/net-worth", icon: TrendingUp },
  { labelKey: "nav.crypto", to: "/crypto", icon: Coins, premiumOnly: true },
  { labelKey: "nav.roi", to: "/roi", icon: Calculator, premiumOnly: true },
  { labelKey: "nav.transactions", to: "/transactions", icon: ArrowLeftRight },
  { labelKey: "nav.accounts", to: "/accounts", icon: Layers },
  { labelKey: "nav.categories", to: "/categories", icon: Tags },
  { labelKey: "nav.cashFlow", to: "/cash-flow", icon: Activity },
  { labelKey: "nav.reports", to: "/reports", icon: PieChart },
  { labelKey: "nav.budget", to: "/budget", icon: Target },
  { labelKey: "nav.allocation", to: "/allocate", icon: Split, tabLabelKey: "nav.allocationShort" },
  { labelKey: "nav.turnover", to: "/turnover", icon: Package, children: TURNOVER_NAV_ITEMS },
  { labelKey: "nav.recurring", to: "/recurring", icon: Repeat },
  { labelKey: "nav.goals", to: "/goals", icon: Flag },
  { labelKey: "nav.advice", to: "/advice", icon: Lightbulb, premiumOnly: true },
  { labelKey: "nav.settings", to: "/settings", icon: Settings },
  { labelKey: "nav.admin", to: "/admin", icon: ShieldCheck, adminOnly: true },
];

/** Порядок путей для нижнего таб-бара на мобильной ширине (<lg) — первые
 * 5 пунктов видны напрямую как вкладки, остальные NAV_ITEMS доступны через
 * вкладку "Ещё" (см. components/layout/MobileTabBar.tsx). Порядок в этом
 * массиве — порядок вкладок слева направо, а не порядок в NAV_ITEMS. */
export const MOBILE_TAB_PATHS: string[] = ["/", "/transactions", "/budget", "/allocate", "/accounts"];

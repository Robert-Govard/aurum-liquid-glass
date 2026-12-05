import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { TURNOVER_NAV_ITEMS } from "@/lib/navigation";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface TurnoverLayoutProps {
  children: ReactNode;
  /** Optional buttons shown at the right of the tab strip (e.g. «Добавить»). */
  actions?: ReactNode;
}

/** Shell for every «Оборот» page. On phones (<lg) the section's sub-pages
 * are a horizontally scrollable tab strip here, since the bottom bar only
 * has room for the section itself; on desktop the sidebar lists them. */
export function TurnoverLayout({ children, actions }: TurnoverLayoutProps) {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <nav className="-mx-1 flex min-w-0 flex-1 gap-1 overflow-x-auto px-1 pb-1 lg:hidden" aria-label={t("nav.turnover")}>
          {TURNOVER_NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end
              className={({ isActive }) =>
                cn(
                  "shrink-0 rounded-full border border-border px-3 py-1.5 text-xs font-medium transition-colors",
                  isActive ? "bg-text-primary text-surface-1" : "bg-surface-1 text-text-secondary"
                )
              }
            >
              {t(item.labelKey)}
            </NavLink>
          ))}
        </nav>
        {actions && <div className="ml-auto flex shrink-0 gap-2">{actions}</div>}
      </div>
      {children}
    </div>
  );
}

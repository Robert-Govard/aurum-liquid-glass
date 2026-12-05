import { Input, Label } from "@/components/ui/Input";
import { useTranslation } from "@/lib/i18n";
import type { TurnoverSettings } from "@/types";

/** Forecast parameters as editable strings — shared by the settings modal
 * (Overview) and the Forecast page, so both edit the same five fields. */
export interface ForecastValues {
  forecast_unit_cost: string;
  forecast_sale_price: string;
  forecast_sale_costs: string;
  forecast_delay_months: string;
  forecast_monthly_topup: string;
}

export function forecastValuesFrom(settings: TurnoverSettings): ForecastValues {
  return {
    forecast_unit_cost: settings.forecast_unit_cost,
    forecast_sale_price: settings.forecast_sale_price,
    forecast_sale_costs: settings.forecast_sale_costs,
    forecast_delay_months: String(settings.forecast_delay_months),
    forecast_monthly_topup: settings.forecast_monthly_topup,
  };
}

/** Converts the form strings back into the settings payload; empty money
 * fields become 0, the delay is at least 0 whole months. */
export function forecastInput(values: ForecastValues) {
  return {
    forecast_unit_cost: values.forecast_unit_cost || "0",
    forecast_sale_price: values.forecast_sale_price || "0",
    forecast_sale_costs: values.forecast_sale_costs || "0",
    forecast_delay_months: Math.max(0, Math.trunc(Number(values.forecast_delay_months) || 0)),
    forecast_monthly_topup: values.forecast_monthly_topup || "0",
  };
}

interface Props {
  idPrefix: string;
  values: ForecastValues;
  onChange: (key: keyof ForecastValues, value: string) => void;
}

const MONEY_FIELDS: { key: keyof ForecastValues; label: "turnover.forecast.unitCost" | "turnover.forecast.salePrice" | "turnover.forecast.saleCosts" | "turnover.forecast.topup" }[] = [
  { key: "forecast_unit_cost", label: "turnover.forecast.unitCost" },
  { key: "forecast_sale_price", label: "turnover.forecast.salePrice" },
  { key: "forecast_sale_costs", label: "turnover.forecast.saleCosts" },
  { key: "forecast_monthly_topup", label: "turnover.forecast.topup" },
];

export function ForecastFields({ idPrefix, values, onChange }: Props) {
  const { t } = useTranslation();
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {MONEY_FIELDS.map(({ key, label }) => (
        <div key={key}>
          <Label htmlFor={`${idPrefix}-${key}`}>{t(label)}</Label>
          <Input
            id={`${idPrefix}-${key}`}
            type="number"
            min="0"
            step="0.01"
            inputMode="decimal"
            value={values[key]}
            onChange={(e) => onChange(key, e.target.value)}
          />
        </div>
      ))}
      <div>
        <Label htmlFor={`${idPrefix}-delay`}>{t("turnover.forecast.delay")}</Label>
        <Input
          id={`${idPrefix}-delay`}
          type="number"
          min="0"
          step="1"
          inputMode="numeric"
          value={values.forecast_delay_months}
          onChange={(e) => onChange("forecast_delay_months", e.target.value)}
        />
      </div>
    </div>
  );
}

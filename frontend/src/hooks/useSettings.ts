import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchSettings, updateSettings } from "@/api/settings";
import { setCurrency } from "@/lib/i18n";
import type { AppSettings } from "@/types";

export function useAppSettings() {
  return useQuery({ queryKey: ["settings"], queryFn: fetchSettings });
}

export function useUpdateAppSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: Partial<AppSettings>) => updateSettings(input),
    onSuccess: (data, input) => {
      queryClient.setQueryData(["settings"], data);
      setCurrency(data.currency);
      // A new income re-derives percent budgets on the server.
      if ("monthly_income" in input) {
        queryClient.invalidateQueries({ queryKey: ["budgets"] });
        queryClient.invalidateQueries({ queryKey: ["budget-status"] });
        queryClient.invalidateQueries({ queryKey: ["financial-alerts"] });
        // ...and with them the plans of from-budget allocation rules.
        queryClient.invalidateQueries({ queryKey: ["allocation-preview"] });
        // ...and the savings plan, which sets shares only with an income.
        queryClient.invalidateQueries({ queryKey: ["savings-plan"] });
      }
    },
  });
}

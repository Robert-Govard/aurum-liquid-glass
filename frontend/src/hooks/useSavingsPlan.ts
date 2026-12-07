import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchSavingsPlan, updateSavingsPlan } from "@/api/savingsPlan";
import type { SavingsPlanInput } from "@/types";

export function useSavingsPlan() {
  return useQuery({ queryKey: ["savings-plan"], queryFn: fetchSavingsPlan });
}

export function useUpdateSavingsPlan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: SavingsPlanInput) => updateSavingsPlan(input),
    onSuccess: (data) => {
      queryClient.setQueryData(["savings-plan"], data);
      // The plan rewrites its budgets' shares, and so their limits.
      queryClient.invalidateQueries({ queryKey: ["budgets"] });
      queryClient.invalidateQueries({ queryKey: ["budget-status"] });
      queryClient.invalidateQueries({ queryKey: ["financial-alerts"] });
      queryClient.invalidateQueries({ queryKey: ["allocation-preview"] });
    },
  });
}

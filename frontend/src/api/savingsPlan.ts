import { api } from "@/api/client";
import type { SavingsPlan, SavingsPlanInput } from "@/types";

export function fetchSavingsPlan() {
  return api.get<SavingsPlan>("/savings-plan");
}

// PUT: the whole plan is replaced at once.
export function updateSavingsPlan(input: SavingsPlanInput) {
  return api.put<SavingsPlan>("/savings-plan", input);
}

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  applyAllocation,
  createAllocationProfile,
  deleteAllocationProfile,
  fetchAllocationProfiles,
  previewAllocation,
  replaceAllocationProfile,
} from "@/api/allocation";
import type { AllocationApplyInput, AllocationProfileInput } from "@/types";

const PROFILES_KEY = ["allocation-profiles"];

export function useAllocationProfiles() {
  return useQuery({ queryKey: PROFILES_KEY, queryFn: fetchAllocationProfiles });
}

/** `amount` is the raw input text; the query only runs for a positive number.
 * While a new preview loads the previous one stays visible
 * (`isPlaceholderData`) — callers must not act on it then. */
export function useAllocationPreview(profileId: number | null, amount: string) {
  const numeric = Number(amount);
  return useQuery({
    queryKey: ["allocation-preview", profileId, amount],
    queryFn: () => previewAllocation({ profile_id: profileId as number, amount }),
    enabled: profileId !== null && Number.isFinite(numeric) && numeric > 0,
    placeholderData: keepPreviousData,
  });
}

export function useSaveAllocationProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: AllocationProfileInput }) =>
      id === null ? createAllocationProfile(input) : replaceAllocationProfile(id, input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PROFILES_KEY });
      queryClient.invalidateQueries({ queryKey: ["allocation-preview"] });
    },
  });
}

export function useDeleteAllocationProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteAllocationProfile(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: PROFILES_KEY }),
  });
}

export function useApplyAllocation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: AllocationApplyInput) => applyAllocation(input),
    // Transfers touch balances, transactions, goals, dashboard and reports —
    // refetch everything rather than chase every dependent query key.
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

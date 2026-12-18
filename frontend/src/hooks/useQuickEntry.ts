import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchQuickEntryStatus,
  issueQuickEntryToken,
  revokeQuickEntryToken,
  updateQuickEntrySettings,
} from "@/api/quickEntry";

const KEY = ["quick-entry"];

export function useQuickEntryStatus() {
  return useQuery({ queryKey: KEY, queryFn: fetchQuickEntryStatus });
}

export function useIssueQuickEntryToken() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: issueQuickEntryToken,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export function useRevokeQuickEntryToken() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: revokeQuickEntryToken,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export function useUpdateQuickEntrySettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateQuickEntrySettings,
    onSuccess: (data) => queryClient.setQueryData(KEY, data),
  });
}

import { api } from "@/api/client";
import type {
  AllocationApplyInput,
  AllocationApplyResult,
  AllocationPreview,
  AllocationProfile,
  AllocationProfileInput,
} from "@/types";

export function fetchAllocationProfiles() {
  return api.get<AllocationProfile[]>("/allocation/profiles");
}

export function createAllocationProfile(input: AllocationProfileInput) {
  return api.post<AllocationProfile>("/allocation/profiles", input);
}

export function replaceAllocationProfile(id: number, input: AllocationProfileInput) {
  return api.put<AllocationProfile>(`/allocation/profiles/${id}`, input);
}

export function deleteAllocationProfile(id: number) {
  return api.delete<void>(`/allocation/profiles/${id}`);
}

export function previewAllocation(input: { profile_id: number; amount: string }) {
  return api.post<AllocationPreview>("/allocation/preview", input);
}

export function applyAllocation(input: AllocationApplyInput) {
  return api.post<AllocationApplyResult>("/allocation/apply", input);
}

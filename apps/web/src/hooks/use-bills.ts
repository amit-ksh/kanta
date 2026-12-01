"use client";

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { approve, exportApproved, getBill, listBills, overrideLine, releaseMessage, submitApproval, type BillDetail } from "@/lib/api";

const billsKey = ["bills"] as const;
const billOptions = (id: string) => ({
  queryKey: ["bill", id],
  queryFn: ({ signal }: { signal: AbortSignal }) => getBill(id, signal),
  enabled: !!id,
  staleTime: 0,
});

export const useBills = () => useQuery({ queryKey: billsKey, queryFn: ({ signal }) => listBills(signal), staleTime: 0 });
export const usePaymentBills = () => useQuery({
  queryKey: [...billsKey, "payments"],
  queryFn: ({ signal }) => listBills(signal, ["APPROVED", "PAID_EXPORTED"]),
});

export function useExportApproved() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: exportApproved,
    onSettled: () => Promise.all([
      client.invalidateQueries({ queryKey: billsKey }),
      client.invalidateQueries({ queryKey: ["bill"] }),
    ]),
  });
}

export const useBill = (id: string, poll = false) => useQuery({ ...billOptions(id),
  refetchInterval: (query) => poll ? 3000 : query.state.data?.status === "DRAFT" ? 2000 : false,
});
export const useBillDetails = (ids: string[]) => useQueries({ queries: ids.map(billOptions) });

function useBillMutation<T>(mutationFn: (input: T) => Promise<BillDetail>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: async (bill) => {
      const { queryKey } = billOptions(bill.id);
      await client.cancelQueries({ queryKey });
      client.setQueryData(queryKey, bill);
      await client.invalidateQueries({ queryKey: billsKey });
    },
  });
}

export function useReleaseMessage() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, approver }: { id: string; approver: string }) => releaseMessage(id, approver),
    onSuccess: () => client.invalidateQueries({ queryKey: ["bill"] }),
  });
}

export const useSubmitApproval = () => useBillMutation(submitApproval);
export const useApprove = () => useBillMutation(({ id, approver }: { id: string; approver: string }) => approve(id, { approver }));
export const useOverrideLine = () => useBillMutation(
  ({ id, line, patch }: { id: string; line: number; patch: Parameters<typeof overrideLine>[2] }) => overrideLine(id, line, patch),
);

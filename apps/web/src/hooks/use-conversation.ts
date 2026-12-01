"use client";

import { useQuery } from "@tanstack/react-query";
import { getConversation } from "@/lib/api";

export function useConversation(phone: string) {
  return useQuery({
    queryKey: ["conversation", phone],
    queryFn: ({ signal }) => getConversation(phone, signal),
    refetchInterval: 2000,
    staleTime: 0,
    retry: false,
  });
}

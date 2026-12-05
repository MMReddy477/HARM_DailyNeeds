import { MutationCache, QueryClient } from "@tanstack/react-query";

// Exported so lib/session can wipe it at session boundaries — cached data outlives logout.
export const queryClient = new QueryClient({
  mutationCache: new MutationCache({
    onSuccess: () => {
      for (const key of ["admin-dashboard-report", "admin-dashboard-recent-ledger", "admin-closing-preview", "admin-alerts", "admin-ledger", "admin-closings", "admin-recommendations", "admin-summary", "admin-reports", "admin-revenue", "admin-purchases", "admin-customers", "customer-lookup", "products", "milk-products", "kits", "milk-tomorrow", "milk-subs"]) {
        void queryClient.invalidateQueries({ queryKey: [key] });
      }
    },
  }),
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchInterval: 30_000,
      refetchOnWindowFocus: true,
      retry: 1,
    },
  },
});

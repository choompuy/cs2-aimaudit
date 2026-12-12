import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 2_000,
      gcTime: 60_000,
      retry: (count, error) => count < 1 && !(error instanceof Error && "status" in error && error.status === 401),
      refetchOnWindowFocus: false,
    },
  },
});

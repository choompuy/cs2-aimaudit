import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import { clearDashboardPlayerParam } from './params'

export type SteamAccount = { steam_id64: string; name: string }
export type AccountsData = { active: string; accounts: SteamAccount[] }

/** The globally selected Steam account (persisted in accounts.json server-side)
 * and the list of accounts the switcher offers. */
export function useAccounts() {
  return useQuery({
    queryKey: ['accounts'],
    queryFn: () => api<AccountsData>('/api/accounts'),
  })
}

/** Switch the global account: every account-scoped view refetches. */
export function useSetActiveAccount() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (steam_id64: string) =>
      api<AccountsData>('/api/accounts/active', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ steam_id64 }),
      }),
    onSuccess: (data) => {
      client.setQueryData(['accounts'], data)
      // a player= override persisted by the old dashboard picker would keep
      // winning over the newly selected account
      clearDashboardPlayerParam()
      client.invalidateQueries({ queryKey: ['library'] })
      client.invalidateQueries({ queryKey: ['dashboard'] })
      client.invalidateQueries({ queryKey: ['import-status'] })
    },
  })
}

import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import type { Permission, User } from '@/lib/types'

export const ME_KEY = ['me'] as const
/** A message for the sign-in page. The next sign-in removes it. */
export const SIGN_IN_NOTICE_KEY = ['sign-in-notice'] as const

/**
 * Switches the signed-in user and drops everything the previous one had loaded.
 * `me` is updated in place: removing it (as `client.clear()` does) would disconnect the
 * components watching it, and the screen would never change.
 */
export function setSignedInUser(client: QueryClient, user: User | null) {
  client.setQueryData(ME_KEY, user)
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] })
}

export function useMe() {
  return useQuery({ queryKey: ME_KEY, queryFn: api.me, staleTime: Infinity, retry: 1 })
}

/** The signed-in user. Only call this under <RequireAuth>. */
export function useUser(): User {
  const { data } = useMe()
  if (!data) throw new Error('useUser was called outside of RequireAuth')
  return data
}

/** Hides controls a role cannot use. The backend makes the real access decision. */
export function useCan() {
  const { permissions } = useUser()
  return (permission: Permission) => permissions.includes(permission)
}

export function useLogin() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      api.login(username, password),
    onSuccess: (user) => setSignedInUser(client, user),
  })
}

export function useLogout() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: api.logout,
    onSuccess: () => setSignedInUser(client, null),
  })
}

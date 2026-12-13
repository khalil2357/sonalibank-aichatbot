import { createContext, useContext, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Navigate, useLocation } from 'react-router-dom'
import { api } from '../lib/api'

export interface Me { id: string; username: string; role: 'viewer' | 'knowledge_admin' | 'super_admin' }
const RANK = { viewer: 1, knowledge_admin: 2, super_admin: 3 }

const Ctx = createContext<{ me: Me | null; can: (r: Me['role']) => boolean; refresh: () => void }>({
  me: null, can: () => false, refresh: () => {},
})

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ['me'], retry: false, staleTime: 60_000,
    queryFn: async () => { try { return (await api.get<Me>('/auth/me')).data } catch { return null } },
  })
  const me = q.data ?? null
  if (q.isLoading) return <div className="grid h-full place-items-center text-[13px] text-muted">Loading…</div>
  return (
    <Ctx.Provider value={{ me, can: (r) => !!me && RANK[me.role] >= RANK[r], refresh: () => qc.invalidateQueries({ queryKey: ['me'] }) }}>
      {children}
    </Ctx.Provider>)
}

export const useAuth = () => useContext(Ctx)

export function RequireAuth({ children }: { children: ReactNode }) {
  const { me } = useAuth()
  const loc = useLocation()
  if (!me) return <Navigate to="/admin/login" replace state={{ from: loc.pathname }} />
  return <>{children}</>
}

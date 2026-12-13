import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../lib/api'
import { useAuth } from './auth'

const NAV: { to: string; label: string; role?: 'knowledge_admin' | 'super_admin' }[] = [
  { to: '/admin', label: 'Overview' },
  { to: '/admin/queue', label: 'Verification queue' },
  { to: '/admin/documents', label: 'Documents' },
  { to: '/admin/import', label: 'Upload & import', role: 'knowledge_admin' },
  { to: '/admin/sources', label: 'Sources & collection' },
  { to: '/admin/indexing', label: 'Indexing' },
  { to: '/admin/reports', label: 'Reports & feedback' },
  { to: '/admin/audit', label: 'Audit log' },
  { to: '/admin/users', label: 'Users', role: 'super_admin' },
]

export default function AdminLayout() {
  const { me, can } = useAuth()
  const qc = useQueryClient()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const logout = async () => {
    try { await api.post('/auth/logout') } finally { qc.setQueryData(['me'], null); nav('/admin/login') }
  }
  return (
    <div className="flex h-full bg-canvas">
      <div className={`fixed inset-0 z-30 bg-black/30 md:hidden ${open ? '' : 'hidden'}`} onClick={() => setOpen(false)} />
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-[248px] flex-col border-r border-line bg-white transition-transform md:static md:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-16 items-center gap-2.5 border-b border-line px-4">
          <img src="/favicon.svg" alt="" className="h-8 w-8" />
          <div className="leading-tight">
            <div className="text-[13px] font-bold uppercase tracking-[0.06em] text-brand">Sonali Bank PLC</div>
            <div className="text-[11.5px] text-muted">Knowledge console</div>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto p-3" aria-label="Administration">
          {NAV.filter((n) => !n.role || can(n.role)).map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === '/admin'} onClick={() => setOpen(false)}
              className={({ isActive }) => `block rounded-md px-3 py-2 text-[13px] font-medium ${isActive ? 'bg-brand-soft text-brand' : 'text-body hover:bg-field hover:text-ink'}`}>
              {n.label}
            </NavLink>))}
        </nav>
        <div className="border-t border-line p-3 text-[12.5px]">
          <div className="font-semibold text-ink">{me?.username}</div>
          <div className="mb-2 text-muted">{me?.role.replace('_', ' ')}</div>
          <button className="btn-outline h-8 w-full" onClick={logout}>Sign out</button>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center gap-3 border-b border-line bg-white px-4 md:hidden">
          <button className="btn-ghost" onClick={() => setOpen(true)} aria-label="Menu">☰</button>
          <span className="text-[14px] font-semibold">Knowledge console</span>
        </header>
        <main className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8"><div className="mx-auto max-w-[1200px]"><Outlet /></div></main>
      </div>
    </div>)
}

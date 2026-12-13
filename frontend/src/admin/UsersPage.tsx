import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, errorMessage } from '../lib/api'
import { useAuth } from './auth'
import { Alert, PageHeader, Table, fmt } from './ui'

interface User { id: string; username: string; role: string; is_active: boolean; created_at: string; last_login_at: string | null; locked: boolean }
const ROLES = ['viewer', 'knowledge_admin', 'super_admin']

export default function UsersPage() {
  const qc = useQueryClient()
  const { me } = useAuth()
  const [form, setForm] = useState({ username: '', password: '', role: 'knowledge_admin' })
  const [msg, setMsg] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const users = useQuery({ queryKey: ['users'], queryFn: async () => (await api.get<User[]>('/admin/users')).data })
  const onErr = (e: unknown) => setMsg({ kind: 'error', text: errorMessage(e) })
  const create = useMutation({ mutationFn: () => api.post('/admin/users', form), onError: onErr,
    onSuccess: () => { setForm({ username: '', password: '', role: 'knowledge_admin' }); setMsg({ kind: 'ok', text: 'User created.' }); qc.invalidateQueries({ queryKey: ['users'] }) } })
  const patch = useMutation({ mutationFn: ({ id, body }: { id: string; body: object }) => api.patch(`/admin/users/${id}`, body), onError: onErr,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['users'] }) })
  return (
    <>
      <PageHeader title="Users" desc="Administrator accounts and roles. Passwords: at least 12 characters with three character classes." />
      {msg && <div className="mb-4"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <form className="card mb-5 grid gap-3 p-4 sm:grid-cols-4 sm:items-end" onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
        <div><label className="label" htmlFor="u">Username</label><input id="u" className="field" required pattern="[A-Za-z0-9._\-]{3,64}" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></div>
        <div><label className="label" htmlFor="p">Initial password</label><input id="p" type="password" autoComplete="new-password" className="field" required minLength={12} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></div>
        <div><label className="label" htmlFor="r">Role</label><select id="r" className="field" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>{ROLES.map((r) => <option key={r} value={r}>{r.replace('_', ' ')}</option>)}</select></div>
        <button className="btn-primary h-10" disabled={create.isPending}>Create user</button>
      </form>
      <div className="card">
        <Table head={['Username', 'Role', 'Status', 'Last login', 'Created', '']} empty={users.data?.length === 0}>
          {users.data?.map((u) => (
            <tr key={u.id}><td className="px-4 py-2 font-medium">{u.username}</td>
              <td className="px-4 py-2">
                <select className="field h-8 w-auto" value={u.role} disabled={u.id === me?.id} aria-label={`Role of ${u.username}`}
                  onChange={(e) => patch.mutate({ id: u.id, body: { role: e.target.value } })}>{ROLES.map((r) => <option key={r} value={r}>{r.replace('_', ' ')}</option>)}</select>
              </td>
              <td className="px-4 py-2">{u.is_active ? (u.locked ? 'Locked (temporary)' : 'Active') : 'Disabled'}</td>
              <td className="px-4 py-2 whitespace-nowrap">{fmt(u.last_login_at)}</td><td className="px-4 py-2 whitespace-nowrap">{fmt(u.created_at)}</td>
              <td className="px-4 py-2">{u.id !== me?.id && <button className="text-[12.5px] font-semibold text-brand" onClick={() => patch.mutate({ id: u.id, body: { is_active: !u.is_active } })}>{u.is_active ? 'Disable' : 'Enable'}</button>}</td></tr>))}
        </Table>
      </div>
    </>)
}

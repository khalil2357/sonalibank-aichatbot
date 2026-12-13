import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api, type Page } from '../lib/api'
import { useAuth } from './auth'
import { Chip, PageHeader, Pager, Table, fmt } from './ui'

interface Entry { id: number; at: string; actor: string | null; action: string; target_type: string | null; target_id: string | null; details: Record<string, unknown>; ip: string | null; result: string }

export default function AuditPage() {
  const { can } = useAuth()
  const [page, setPage] = useState(1)
  const [action, setAction] = useState('')
  const [actor, setActor] = useState('')
  const params = { page, action: action || undefined, actor: actor || undefined }
  const { data } = useQuery({ queryKey: ['audit', params], placeholderData: keepPreviousData,
    queryFn: async () => (await api.get<Page<Entry>>('/admin/audit', { params })).data })
  return (
    <>
      <PageHeader title="Audit log" desc={can('super_admin') ? 'Append-only record of all administrative actions.' : 'Your own administrative actions (super administrators see all).'} />
      <div className="card">
        <div className="flex flex-wrap gap-2 border-b border-line p-3">
          <select className="field max-w-[220px]" value={action} onChange={(e) => { setAction(e.target.value); setPage(1) }} aria-label="Action">
            <option value="">All actions</option>
            {['auth.', 'document.', 'knowledge.', 'source.', 'collection.', 'indexing.', 'user.'].map((a) => <option key={a} value={a}>{a.replace('.', '')}</option>)}
          </select>
          {can('super_admin') && <input className="field max-w-[200px]" placeholder="Actor username" value={actor} onChange={(e) => { setActor(e.target.value); setPage(1) }} aria-label="Actor" />}
        </div>
        <Table head={['Time', 'Actor', 'Action', 'Target', 'Result', 'IP', 'Details']} empty={data?.items.length === 0}>
          {data?.items.map((a) => (
            <tr key={a.id}><td className="px-4 py-2 whitespace-nowrap">{fmt(a.at)}</td><td className="px-4 py-2">{a.actor || '—'}</td>
              <td className="px-4 py-2 font-medium">{a.action}</td><td className="px-4 py-2 text-[12px] text-body">{a.target_type}{a.target_id ? ` ${a.target_id.slice(0, 8)}…` : ''}</td>
              <td className="px-4 py-2"><Chip s={a.result} /></td><td className="px-4 py-2 text-[12px]">{a.ip || '—'}</td>
              <td className="max-w-[320px] truncate px-4 py-2 text-[12px] text-body" title={JSON.stringify(a.details)}>{JSON.stringify(a.details)}</td></tr>))}
        </Table>
        {data && <Pager page={page} pageSize={50} total={data.total} onPage={setPage} />}
      </div>
    </>)
}

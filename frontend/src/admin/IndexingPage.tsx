import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, errorMessage } from '../lib/api'
import { useAuth } from './auth'
import { Alert, Chip, PageHeader, Stat, Table, fmt } from './ui'

interface Job { id: string; kind: string; status: string; created_at: string; finished_at: string | null; chunks_indexed: number; collection: string | null; error: string | null }
interface Status { collection: string | null; vector_points: number; indexed_chunks: number; index_version: number; embedding_model: string }

export default function IndexingPage() {
  const qc = useQueryClient()
  const { can } = useAuth()
  const [msg, setMsg] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const status = useQuery({ queryKey: ['idx-status'], refetchInterval: 5000, queryFn: async () => (await api.get<Status>('/indexing/status')).data })
  const jobs = useQuery({ queryKey: ['idx-jobs'], refetchInterval: 5000, queryFn: async () => (await api.get<Job[]>('/indexing/jobs')).data })
  const run = useMutation({
    mutationFn: (kind: 'full' | 'incremental') => api.post('/indexing/run', { kind }),
    onSuccess: () => { setMsg({ kind: 'ok', text: 'Indexing job queued.' }); qc.invalidateQueries({ queryKey: ['idx-jobs'] }) },
    onError: (e) => setMsg({ kind: 'error', text: errorMessage(e) }),
  })
  const s = status.data
  return (
    <>
      <PageHeader title="Indexing" desc="Only approved document versions are embedded into the production vector collection."
        actions={can('knowledge_admin') && (<>
          <button className="btn-outline" disabled={run.isPending} onClick={() => run.mutate('incremental')}>Incremental re-index</button>
          <button className="btn-primary" disabled={run.isPending} onClick={() => run.mutate('full')}>Full rebuild</button></>)} />
      {msg && <div className="mb-4"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Live collection" value={<span className="text-[16px]">{s?.collection || '—'}</span>} hint="Alias sbl_kb" />
        <Stat label="Vectors" value={s?.vector_points ?? '—'} />
        <Stat label="Indexed chunks" value={s?.indexed_chunks ?? '—'} hint={s && s.vector_points !== s.indexed_chunks ? 'Mismatch: run a full rebuild' : 'In sync'} />
        <Stat label="Embedding model" value={<span className="text-[16px]">{s?.embedding_model || '—'}</span>} hint={`Index version ${s?.index_version ?? '—'}`} />
      </div>
      <div className="card">
        <Table head={['Created', 'Kind', 'Status', 'Chunks', 'Collection', 'Finished', 'Error']} empty={jobs.data?.length === 0}>
          {jobs.data?.map((j) => (
            <tr key={j.id}><td className="px-4 py-2 whitespace-nowrap">{fmt(j.created_at)}</td><td className="px-4 py-2">{j.kind}</td>
              <td className="px-4 py-2"><Chip s={j.status} /></td><td className="px-4 py-2 tabular-nums">{j.chunks_indexed}</td>
              <td className="px-4 py-2">{j.collection || '—'}</td><td className="px-4 py-2 whitespace-nowrap">{fmt(j.finished_at)}</td>
              <td className="px-4 py-2 text-danger">{j.error || ''}</td></tr>))}
        </Table>
      </div>
    </>)
}

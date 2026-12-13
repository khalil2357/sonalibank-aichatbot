import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { Chip, PageHeader, Stat, fmt } from './ui'

interface Overview {
  documents_by_status: Record<string, number>; documents_by_category: Record<string, number>; verification_queue: number
  indexed_chunks: number; vector_points: number; approved_records: Record<string, number>; feedback: Record<string, number>
  last_collection: null | { status: string; started_at: string; finished_at: string | null; new: number; changed: number; failures: number }
  last_index_job: null | { kind: string; status: string; finished_at: string | null; chunks_indexed: number; error: string | null }
}

export default function OverviewPage() {
  const { data: o } = useQuery({ queryKey: ['overview'], queryFn: async () => (await api.get<Overview>('/admin/overview')).data, refetchInterval: 15000 })
  if (!o) return <p className="text-[13px] text-muted">Loading…</p>
  const s = o.documents_by_status
  const total = Object.values(s).reduce((a, b) => a + b, 0)
  return (
    <>
      <PageHeader title="Overview" desc="Knowledge base status. Only approved documents are retrievable by the assistant." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Documents" value={total} hint={`${s.approved || 0} approved · ${s.rejected || 0} rejected · ${s.archived || 0} archived`} />
        <Stat label="Awaiting verification" value={<Link to="/admin/queue" className="text-warn hover:underline">{o.verification_queue}</Link>} hint="New documents and new versions" />
        <Stat label="Indexed chunks" value={o.indexed_chunks} hint={`${o.vector_points} vectors in Qdrant`} />
        <Stat label="Feedback" value={(o.feedback.helpful || 0) + (o.feedback.not_helpful || 0)} hint={`${o.feedback.helpful || 0} helpful · ${o.feedback.not_helpful || 0} not helpful`} />
      </div>
      <div className="mt-5 grid gap-4 lg:grid-cols-3">
        <div className="card p-4">
          <h2 className="mb-3 text-[13px] font-semibold">Documents by category</h2>
          <dl className="space-y-1.5 text-[13px]">
            {Object.entries(o.documents_by_category).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
              <div key={k} className="flex justify-between"><dt className="capitalize text-body">{k}</dt><dd className="font-semibold tabular-nums">{v}</dd></div>))}
          </dl>
        </div>
        <div className="card p-4">
          <h2 className="mb-3 text-[13px] font-semibold">Approved structured records</h2>
          <dl className="space-y-1.5 text-[13px]">
            {Object.entries(o.approved_records).map(([k, v]) => (
              <div key={k} className="flex justify-between"><dt className="capitalize text-body">{k}</dt><dd className="font-semibold tabular-nums">{v}</dd></div>))}
            {!Object.keys(o.approved_records).length && <p className="text-muted">None approved yet.</p>}
          </dl>
        </div>
        <div className="card space-y-4 p-4 text-[13px]">
          <div>
            <h2 className="mb-1.5 font-semibold">Last collection run</h2>
            {o.last_collection ? (<div className="space-y-1 text-body">
              <div className="flex items-center gap-2"><Chip s={o.last_collection.status} /> {fmt(o.last_collection.started_at)}</div>
              <div>{o.last_collection.new} new · {o.last_collection.changed} changed · {o.last_collection.failures} failed</div>
            </div>) : <p className="text-muted">No runs yet.</p>}
          </div>
          <div>
            <h2 className="mb-1.5 font-semibold">Last index job</h2>
            {o.last_index_job ? (<div className="space-y-1 text-body">
              <div className="flex items-center gap-2"><Chip s={o.last_index_job.status} /> {o.last_index_job.kind} · {fmt(o.last_index_job.finished_at)}</div>
              <div>{o.last_index_job.chunks_indexed} chunks{o.last_index_job.error ? ` · ${o.last_index_job.error}` : ''}</div>
            </div>) : <p className="text-muted">No jobs yet.</p>}
          </div>
        </div>
      </div>
    </>)
}

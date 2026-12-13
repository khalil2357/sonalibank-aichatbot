import { Fragment, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { api, errorMessage } from '../lib/api'
import { useAuth } from './auth'
import { CATEGORIES, type Doc, type Version } from './types'
import { Alert, Chip, PageHeader, fmt } from './ui'

interface Rec { id: string; record_type: string; status: string; version: number; data: Record<string, unknown> }

export default function DocumentDetailPage() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const { can } = useAuth()
  const editor = can('knowledge_admin')
  const [version, setVersion] = useState<number | null>(null)
  const [msg, setMsg] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const [reason, setReason] = useState('')
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState({ title: '', category: '', description: '' })

  const doc = useQuery({ queryKey: ['doc', id], queryFn: async () => (await api.get<Doc>(`/documents/${id}`)).data })
  const versions = useQuery({ queryKey: ['versions', id], queryFn: async () => (await api.get<Version[]>(`/documents/${id}/versions`)).data })
  const v = version ?? doc.data?.current_version ?? null
  const text = useQuery({
    queryKey: ['version', id, v], enabled: v !== null,
    queryFn: async () => (await api.get<Version>(`/documents/${id}/versions/${v}`)).data,
  })
  const records = useQuery({
    queryKey: ['records', id],
    queryFn: async () => (await api.get<{ items: Rec[]; total: number }>('/knowledge/records', { params: { document_id: id, page_size: 20 } })).data,
  })

  const act = useMutation({
    mutationFn: async ({ path, body }: { path: string; body: object }) => (await api.post(`/documents/${id}/${path}`, body)).data,
    onSuccess: (_, vars) => {
      const done: Record<string, string> = {
        approve: 'Document approved; indexing has been scheduled.', reject: 'Document rejected.',
        archive: 'Document archived; it has been removed from the index.', restore: 'Document restored to pending.',
        reextract: 'Extraction re-run. If the text changed, a new version is now awaiting review.',
      }
      setMsg({ kind: 'ok', text: done[vars.path] ?? 'Done.' })
      setReason('')
      qc.invalidateQueries({ queryKey: ['doc', id] }); qc.invalidateQueries({ queryKey: ['records', id] })
      qc.invalidateQueries({ queryKey: ['documents'] }); qc.invalidateQueries({ queryKey: ['overview'] })
    },
    onError: (e) => setMsg({ kind: 'error', text: errorMessage(e) }),
  })
  const save = useMutation({
    mutationFn: async () => (await api.patch(`/documents/${id}`, form)).data,
    onSuccess: () => { setEditing(false); setMsg({ kind: 'ok', text: 'Changes saved.' }); qc.invalidateQueries({ queryKey: ['doc', id] }) },
    onError: (e) => setMsg({ kind: 'error', text: errorMessage(e) }),
  })

  const d = doc.data
  if (doc.isError) return <Alert kind="error">Document not found.</Alert>
  if (!d) return <p className="text-[13px] text-muted">Loading…</p>
  const reviewable = d.status === 'pending' || d.has_pending_version
  const flags = Object.entries(d.flags || {})

  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link to="/admin/documents" className="text-brand hover:underline">← Documents</Link></div>
      <PageHeader title={d.title} desc={d.description || undefined} actions={editor && (
        <>
          {reviewable && <button className="btn-primary" disabled={act.isPending} onClick={() => act.mutate({ path: 'approve', body: {} })}>Approve v{d.current_version}</button>}
          {(d.status === 'archived' || d.status === 'rejected') && <button className="btn-outline" onClick={() => act.mutate({ path: 'restore', body: {} })}>Restore to pending</button>}
          {d.status === 'approved' && <button className="btn-outline" onClick={() => act.mutate({ path: 'archive', body: { note: 'Archived from dashboard' } })}>Archive</button>}
          <button className="btn-ghost" disabled={act.isPending} title="Re-run text extraction on the stored original file"
            onClick={() => act.mutate({ path: 'reextract', body: {} })}>Re-extract</button>
          <button className="btn-ghost" onClick={() => { setForm({ title: d.title, category: d.category, description: d.description || '' }); setEditing(!editing) }}>Edit metadata</button>
        </>)} />
      {msg && <div className="mb-4"><Alert kind={msg.kind}>{msg.text}</Alert></div>}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card space-y-2.5 p-4 text-[13px] lg:col-span-1">
          <Row k="Status"><Chip s={d.status} />{d.has_pending_version && <span className="ml-1 chip bg-warn-soft text-warn">new version v{d.current_version}</span>}</Row>
          <Row k="Category"><span className="capitalize">{d.category}</span></Row>
          <Row k="Language">{d.language}</Row>
          <Row k="Source type">{d.source_type.replace('_', ' ')}</Row>
          <Row k="Source URL">{d.source_url ? <a className="break-all text-brand hover:underline" href={d.source_url} target="_blank" rel="noopener noreferrer">{d.source_url}</a> : '—'}</Row>
          <Row k="Published">{d.publication_date || 'Not stated in source'}</Row>
          <Row k="Collected">{fmt(d.collected_at)}</Row>
          <Row k="Last verified">{fmt(d.last_verified_at)}</Row>
          <Row k="Live version">{d.approved_version ? `v${d.approved_version}` : 'None (not in index)'}</Row>
          <Row k="Indexed chunks">{d.chunk_count ?? 0}</Row>
          <Row k="Extraction"><Chip s={d.extraction_status || 'ok'} /></Row>
          {d.rejection_reason && <Row k="Rejection reason">{d.rejection_reason}</Row>}
          {flags.length > 0 && (
            <div className="rounded-md bg-warn-soft p-2.5 text-[12.5px] text-warn">
              <div className="mb-1 font-semibold">Flags for review</div>
              {flags.map(([k, val]) => <div key={k}>{k.replace('_', ' ')}: {String(val)}</div>)}
            </div>)}
          {editor && reviewable && (
            <div className="border-t border-line pt-3">
              <label className="label" htmlFor="reason">Reject with reason</label>
              <textarea id="reason" className="field h-20 py-2" value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)} />
              <button className="btn-danger mt-2 w-full" disabled={reason.trim().length < 3 || act.isPending}
                onClick={() => act.mutate({ path: 'reject', body: { reason } })}>Reject{d.has_pending_version ? ' new version' : ''}</button>
            </div>)}
        </div>

        <div className="space-y-4 lg:col-span-2">
          {editing && (
            <form className="card space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
              <div><label className="label" htmlFor="t">Title</label><input id="t" className="field" value={form.title} maxLength={300} onChange={(e) => setForm({ ...form, title: e.target.value })} /></div>
              <div><label className="label" htmlFor="c">Category</label>
                <select id="c" className="field" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</select></div>
              <div><label className="label" htmlFor="ds">Description</label><textarea id="ds" className="field h-20 py-2" value={form.description} maxLength={2000} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
              <button className="btn-primary" disabled={save.isPending}>Save</button>
            </form>)}
          <div className="card">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
              <h2 className="text-[13px] font-semibold">Extracted text (what the assistant will use)</h2>
              <div className="flex items-center gap-2">
                <select className="field h-8 w-auto" value={v ?? ''} onChange={(e) => setVersion(Number(e.target.value))} aria-label="Version">
                  {versions.data?.map((x) => <option key={x.version} value={x.version}>v{x.version} · {x.extraction_status} · {x.char_count} chars</option>)}
                </select>
                {text.data?.raw_path && <a className="btn-outline h-8" href={`/api/v1/documents/${id}/versions/${v}/raw`}>Download original</a>}
              </div>
            </div>
            {text.data?.extraction_error && <div className="px-4 pt-3"><Alert>{text.data.extraction_error}</Alert></div>}
            <pre className="max-h-[520px] overflow-auto px-4 py-3 font-sans text-[13px] leading-relaxed whitespace-pre-wrap text-ink">{text.data?.text || (text.isLoading ? 'Loading…' : 'No text extracted.')}</pre>
          </div>
          <div className="card">
            <h2 className="border-b border-line px-4 py-2.5 text-[13px] font-semibold">Structured records ({records.data?.total ?? 0})</h2>
            <div className="max-h-[360px] divide-y divide-line overflow-auto">
              {records.data?.items.map((r) => (
                <div key={r.id} className="px-4 py-2.5 text-[12.5px]">
                  <div className="mb-1 flex items-center gap-2"><span className="chip bg-field text-body">{r.record_type}</span><Chip s={r.status} /><span className="text-muted">v{r.version}</span></div>
                  <dl className="grid grid-cols-[140px_1fr] gap-x-3 gap-y-0.5">
                    {Object.entries(r.data).map(([k, val]) => (<Fragment key={k}>
                      <dt className="text-muted">{k.replaceAll('_', ' ')}</dt>
                      <dd className="break-words text-ink">{val === null ? <span className="text-muted italic">not stated</span> : Array.isArray(val) ? val.join(' · ') : String(val)}</dd>
                    </Fragment>))}
                  </dl>
                </div>))}
              {records.data?.total === 0 && <p className="px-4 py-6 text-center text-[13px] text-muted">No structured records.</p>}
            </div>
          </div>
        </div>
      </div>
    </>)
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="grid grid-cols-[110px_1fr] gap-2"><span className="text-muted">{k}</span><span className="min-w-0 text-ink">{children}</span></div>
}

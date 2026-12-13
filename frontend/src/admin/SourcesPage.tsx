import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, errorMessage, type Page } from '../lib/api'
import { useAuth } from './auth'
import { Alert, Chip, PageHeader, Table, fmt } from './ui'

interface Source { id: string; url: string; enabled: boolean; category_hint: string | null; created_at: string }
interface Run { id: string; trigger: string; status: string; started_at: string; finished_at: string | null; pages_fetched: number; documents_new: number; documents_changed: number; documents_unchanged: number; failures: number }
interface Ev { url: string; outcome: string; http_status: number | null; reason: string | null }

export default function SourcesPage() {
  const qc = useQueryClient()
  const { can } = useAuth()
  const editor = can('knowledge_admin')
  const [url, setUrl] = useState('')
  const [runId, setRunId] = useState<string | null>(null)
  const [msg, setMsg] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const sources = useQuery({ queryKey: ['sources'], queryFn: async () => (await api.get<Source[]>('/sources')).data })
  const runs = useQuery({ queryKey: ['runs'], refetchInterval: 10000, queryFn: async () => (await api.get<Page<Run>>('/collections')).data })
  const events = useQuery({ queryKey: ['events', runId], enabled: !!runId,
    queryFn: async () => (await api.get<Page<Ev>>(`/collections/${runId}/events`, { params: { page_size: 100 } })).data })
  const onErr = (e: unknown) => setMsg({ kind: 'error', text: errorMessage(e) })
  const add = useMutation({ mutationFn: () => api.post('/sources', { url }), onError: onErr,
    onSuccess: () => { setUrl(''); qc.invalidateQueries({ queryKey: ['sources'] }) } })
  const toggle = useMutation({ mutationFn: (s: Source) => api.patch(`/sources/${s.id}`, { enabled: !s.enabled }), onError: onErr,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['sources'] }) })
  const run = useMutation({ mutationFn: () => api.post('/collections/run', { max_pages: 150 }), onError: onErr,
    onSuccess: () => { setMsg({ kind: 'ok', text: 'Collection started. robots.txt is enforced; new and changed documents will appear in the verification queue.' }); qc.invalidateQueries({ queryKey: ['runs'] }) } })

  return (
    <>
      <PageHeader title="Sources & collection" desc="Seed URLs on official hosts. The collector honours robots.txt, waits between requests and never overwrites originals."
        actions={editor && <button className="btn-primary" disabled={run.isPending} onClick={() => run.mutate()}>Run collection</button>} />
      {msg && <div className="mb-4"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <div className="card mb-5">
        <h2 className="border-b border-line px-4 py-2.5 text-[13px] font-semibold">Collection history</h2>
        <Table head={['Started', 'Trigger', 'Status', 'Fetched', 'New', 'Changed', 'Unchanged', 'Failed', '']} empty={runs.data?.items.length === 0}>
          {runs.data?.items.map((r) => (
            <tr key={r.id} className={runId === r.id ? 'bg-brand-soft' : ''}>
              <td className="px-4 py-2 whitespace-nowrap">{fmt(r.started_at)}</td><td className="px-4 py-2">{r.trigger}</td>
              <td className="px-4 py-2"><Chip s={r.status} /></td>
              {[r.pages_fetched, r.documents_new, r.documents_changed, r.documents_unchanged, r.failures].map((n, i) => <td key={i} className="px-4 py-2 tabular-nums">{n}</td>)}
              <td className="px-4 py-2"><button className="text-[12.5px] font-semibold text-brand hover:underline" onClick={() => setRunId(r.id)}>Events</button></td>
            </tr>))}
        </Table>
      </div>
      {runId && (
        <div className="card mb-5">
          <h2 className="flex justify-between border-b border-line px-4 py-2.5 text-[13px] font-semibold">Run events <button className="text-muted" onClick={() => setRunId(null)}>✕</button></h2>
          <div className="max-h-[360px] overflow-auto">
            <Table head={['Outcome', 'HTTP', 'URL', 'Reason']} empty={events.data?.items.length === 0}>
              {events.data?.items.map((e, i) => (
                <tr key={i}><td className="px-4 py-1.5"><Chip s={e.outcome} /></td><td className="px-4 py-1.5">{e.http_status ?? '—'}</td>
                  <td className="max-w-[420px] truncate px-4 py-1.5" title={e.url}>{e.url.replace('https://www.sonalibank.com.bd', '')}</td>
                  <td className="px-4 py-1.5 text-body">{e.reason || ''}</td></tr>))}
            </Table>
          </div>
        </div>)}
      <div className="card">
        <h2 className="border-b border-line px-4 py-2.5 text-[13px] font-semibold">Additional sources</h2>
        {editor && (
          <form className="flex gap-2 border-b border-line p-3" onSubmit={(e) => { e.preventDefault(); add.mutate() }}>
            <input className="field" type="url" required placeholder="https://www.sonalibank.com.bd/..." value={url} onChange={(e) => setUrl(e.target.value)} aria-label="Source URL" />
            <button className="btn-primary" disabled={add.isPending}>Add</button>
          </form>)}
        <Table head={['URL', 'Enabled', 'Added', '']} empty={sources.data?.length === 0}>
          {sources.data?.map((s) => (
            <tr key={s.id}><td className="px-4 py-2 break-all">{s.url}</td><td className="px-4 py-2">{s.enabled ? 'Yes' : 'No'}</td>
              <td className="px-4 py-2 whitespace-nowrap">{fmt(s.created_at)}</td>
              <td className="px-4 py-2">{editor && <button className="text-[12.5px] font-semibold text-brand" onClick={() => toggle.mutate(s)}>{s.enabled ? 'Disable' : 'Enable'}</button>}</td></tr>))}
        </Table>
        <p className="px-4 py-3 text-[12px] text-muted">Built-in seeds are listed in data/metadata/seed_urls.json. Paths disallowed by robots.txt (for example /feedback/) are never crawled; add such documents through Upload.</p>
      </div>
    </>)
}

import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api, type Page } from '../lib/api'
import { CATEGORIES, type Doc } from './types'
import { Chip, PageHeader, Pager, Table, fmt } from './ui'

export default function DocumentsPage({ queue = false }: { queue?: boolean }) {
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [category, setCategory] = useState('')
  const [q, setQ] = useState('')
  const params = { page, page_size: 25, status: queue ? 'review' : status || undefined, category: category || undefined, q: q || undefined }
  const { data, isFetching } = useQuery({
    queryKey: ['documents', params], placeholderData: keepPreviousData,
    queryFn: async () => (await api.get<Page<Doc>>('/documents', { params })).data,
  })
  return (
    <>
      <PageHeader title={queue ? 'Verification queue' : 'Documents'}
        desc={queue ? 'New documents and new versions of approved documents. Nothing here is visible to customers until approved.'
                    : 'All collected, uploaded and imported knowledge documents.'} />
      <div className="card">
        <div className="flex flex-wrap gap-2 border-b border-line p-3">
          <input className="field max-w-xs" placeholder="Search title or URL" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} aria-label="Search" />
          {!queue && (
            <select className="field max-w-[160px]" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }} aria-label="Status">
              <option value="">All statuses</option>
              {['pending', 'approved', 'rejected', 'archived'].map((s) => <option key={s}>{s}</option>)}
            </select>)}
          <select className="field max-w-[160px]" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1) }} aria-label="Category">
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
          </select>
          {isFetching && <span className="self-center text-[12px] text-muted">Loading…</span>}
        </div>
        <Table head={['Title', 'Category', 'Status', 'Version', 'Source', 'Collected']} empty={data?.items.length === 0}>
          {data?.items.map((d) => (
            <tr key={d.id} className="hover:bg-canvas">
              <td className="max-w-[360px] px-4 py-2.5">
                <Link to={`/admin/documents/${d.id}`} className="font-medium text-ink hover:text-brand">{d.title}</Link>
                {Object.keys(d.flags).some((k) => k === 'injection_suspect' || k === 'extraction') &&
                  <span className="ml-2 chip bg-danger-soft text-danger">flagged</span>}
              </td>
              <td className="px-4 py-2.5 capitalize">{d.category}</td>
              <td className="px-4 py-2.5"><Chip s={d.status} />{d.has_pending_version && <span className="ml-1 chip bg-warn-soft text-warn">new version</span>}</td>
              <td className="px-4 py-2.5 tabular-nums">v{d.current_version}{d.approved_version ? ` (live v${d.approved_version})` : ''}</td>
              <td className="px-4 py-2.5 text-body">{d.source_type.replace('_', ' ')}</td>
              <td className="px-4 py-2.5 whitespace-nowrap text-body">{fmt(d.collected_at)}</td>
            </tr>))}
        </Table>
        {data && <Pager page={page} pageSize={25} total={data.total} onPage={setPage} />}
      </div>
    </>)
}

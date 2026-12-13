import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api, type Page } from '../lib/api'
import { PageHeader, Pager, Stat, Table, fmt } from './ui'

interface Item { id: string; title: string; url: string | null; status: string; error?: string; chars?: number; pattern?: string; extraction?: string }
interface Quality {
  documents: number; failed_or_partial_extractions: Item[]; image_based_pdfs: Item[]; short_documents: Item[]
  missing_publication_date: number; injection_suspects: Item[]; language_distribution: Record<string, number>
  product_records_without_structured_fields: number; duplicates: { a: { id: string; title: string }; b: { id: string; title: string }; similarity: number }[]
}
interface Fb { id: string; rating: string; comment: string | null; created_at: string; answer: string; intent: string; language: string; citations: string[] }

function DocList({ title, items, extra }: { title: string; items: Item[]; extra?: (i: Item) => string }) {
  return (
    <div className="card">
      <h2 className="border-b border-line px-4 py-2.5 text-[13px] font-semibold">{title} ({items.length})</h2>
      <ul className="max-h-64 divide-y divide-line overflow-auto text-[13px]">
        {items.map((i) => <li key={i.id} className="px-4 py-2"><Link className="text-ink hover:text-brand" to={`/admin/documents/${i.id}`}>{i.title}</Link>
          {extra && <div className="text-[12px] text-muted">{extra(i)}</div>}</li>)}
        {!items.length && <li className="px-4 py-4 text-muted">None.</li>}
      </ul>
    </div>)
}

export default function ReportsPage() {
  const [page, setPage] = useState(1)
  const q = useQuery({ queryKey: ['quality'], queryFn: async () => (await api.get<Quality>('/admin/reports/quality')).data })
  const fb = useQuery({ queryKey: ['feedback', page], queryFn: async () => (await api.get<Page<Fb>>('/admin/feedback', { params: { page } })).data })
  const d = q.data
  return (
    <>
      <PageHeader title="Reports & feedback" desc="Data quality checks over the latest version of every document, and customer feedback on answers." />
      {!d ? <p className="text-[13px] text-muted">Loading…</p> : (<>
        <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Documents" value={d.documents} hint={Object.entries(d.language_distribution).map(([k, v]) => `${k}: ${v}`).join(' · ')} />
          <Stat label="Failed / partial extraction" value={d.failed_or_partial_extractions.length} hint={`${d.image_based_pdfs.length} image-based PDFs`} />
          <Stat label="No publication date" value={d.missing_publication_date} hint="Left empty: never guessed" />
          <Stat label="Possible duplicates" value={d.duplicates.length} hint="Similarity ≥ 0.95" />
        </div>
        <div className="mb-5 grid gap-4 lg:grid-cols-2">
          <DocList title="Failed or partial extractions" items={d.failed_or_partial_extractions} extra={(i) => `${i.extraction}: ${i.error || ''}`} />
          <DocList title="Injection-suspect content" items={d.injection_suspects} extra={(i) => `Pattern: ${i.pattern}`} />
          <DocList title="Very short documents" items={d.short_documents} extra={(i) => `${i.chars} characters`} />
          <div className="card">
            <h2 className="border-b border-line px-4 py-2.5 text-[13px] font-semibold">Possible duplicates ({d.duplicates.length})</h2>
            <ul className="max-h-64 divide-y divide-line overflow-auto text-[13px]">
              {d.duplicates.map((x, i) => <li key={i} className="px-4 py-2"><Link className="hover:text-brand" to={`/admin/documents/${x.a.id}`}>{x.a.title}</Link> ↔ <Link className="hover:text-brand" to={`/admin/documents/${x.b.id}`}>{x.b.title}</Link> <span className="text-muted">({x.similarity})</span></li>)}
              {!d.duplicates.length && <li className="px-4 py-4 text-muted">None.</li>}
            </ul>
          </div>
        </div>
      </>)}
      <div className="card">
        <h2 className="border-b border-line px-4 py-2.5 text-[13px] font-semibold">Customer feedback</h2>
        <Table head={['When', 'Rating', 'Intent', 'Answer', 'Sources']} empty={fb.data?.items.length === 0}>
          {fb.data?.items.map((f) => (
            <tr key={f.id}><td className="px-4 py-2 whitespace-nowrap">{fmt(f.created_at)}</td>
              <td className="px-4 py-2"><span className={`chip ${f.rating === 'helpful' ? 'bg-brand-soft text-brand' : 'bg-danger-soft text-danger'}`}>{f.rating.replace('_', ' ')}</span></td>
              <td className="px-4 py-2">{f.intent}</td><td className="max-w-[420px] px-4 py-2"><div className="line-clamp-3">{f.answer}</div>{f.comment && <div className="mt-1 text-muted">“{f.comment}”</div>}</td>
              <td className="px-4 py-2 text-[12px] text-body">{f.citations.join(', ')}</td></tr>))}
        </Table>
        {fb.data && <Pager page={page} pageSize={25} total={fb.data.total} onPage={setPage} />}
      </div>
    </>)
}

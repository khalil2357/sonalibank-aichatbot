import type { ReactNode } from 'react'

const STATUS: Record<string, string> = {
  approved: 'bg-brand-soft text-brand', pending: 'bg-warn-soft text-warn', rejected: 'bg-danger-soft text-danger',
  archived: 'bg-field text-muted', succeeded: 'bg-brand-soft text-brand', running: 'bg-warn-soft text-warn',
  queued: 'bg-field text-muted', failed: 'bg-danger-soft text-danger', partial: 'bg-warn-soft text-warn',
  ok: 'bg-brand-soft text-brand', success: 'bg-brand-soft text-brand', failure: 'bg-danger-soft text-danger',
}
export const Chip = ({ s }: { s: string }) => <span className={`chip ${STATUS[s] || 'bg-field text-body'}`}>{s.replace('_', ' ')}</span>

export function PageHeader({ title, desc, actions }: { title: string; desc?: string; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
      <div><h1 className="text-[20px] font-bold text-ink">{title}</h1>{desc && <p className="mt-0.5 text-[13px] text-body">{desc}</p>}</div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>)
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="card p-4">
      <div className="text-[11px] font-semibold uppercase tracking-[0.06em] text-muted">{label}</div>
      <div className="mt-1 text-[24px] font-bold text-ink tabular-nums">{value}</div>
      {hint && <div className="mt-0.5 text-[12px] text-muted">{hint}</div>}
    </div>)
}

export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-[12.5px] text-body">
      <span>{total} total</span>
      <div className="flex items-center gap-2">
        <button className="btn-outline h-8" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <span className="tabular-nums">{page} / {pages}</span>
        <button className="btn-outline h-8" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </div>)
}

export function Table({ head, children, empty }: { head: string[]; children: ReactNode; empty?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-[13px]">
        <thead className="border-b border-line bg-canvas text-[11px] font-semibold uppercase tracking-[0.05em] text-muted">
          <tr>{head.map((h) => <th key={h} className="px-4 py-2.5 whitespace-nowrap">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-line">{children}</tbody>
      </table>
      {empty && <p className="px-4 py-8 text-center text-[13px] text-muted">Nothing to show.</p>}
    </div>)
}

export const fmt = (d?: string | null) => (d ? new Date(d).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '—')

export function Alert({ kind = 'info', children }: { kind?: 'info' | 'error' | 'ok'; children: ReactNode }) {
  const cls = kind === 'error' ? 'bg-danger-soft text-danger' : kind === 'ok' ? 'bg-brand-soft text-brand' : 'bg-warn-soft text-warn'
  return <div role={kind === 'error' ? 'alert' : 'status'} className={`rounded-md px-3 py-2 text-[12.5px] ${cls}`}>{children}</div>
}

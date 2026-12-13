import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../lib/api'
import { CATEGORIES } from './types'
import { Alert, PageHeader } from './ui'

export default function ImportPage() {
  const nav = useNavigate()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const [importRes, setImportRes] = useState<{ imported: number; invalid: number; errors: { index: number; errors: string[] }[] } | null>(null)

  const upload = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const fd = new FormData(e.currentTarget)
    const f = fd.get('file') as File
    if (!f || !f.size) return setMsg({ kind: 'error', text: 'Choose a PDF file.' })
    if (f.size > 25 * 1024 * 1024) return setMsg({ kind: 'error', text: 'File exceeds 25 MB.' })
    for (const k of ['source_url', 'publication_date']) if (!fd.get(k)) fd.delete(k)
    setBusy(true); setMsg(null)
    try {
      const { data } = await api.post('/documents/upload', fd)
      nav(`/admin/documents/${data.id}`)
    } catch (err) { setMsg({ kind: 'error', text: errorMessage(err) }) } finally { setBusy(false) }
  }

  const importJson = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const fd = new FormData(e.currentTarget)
    setBusy(true); setMsg(null); setImportRes(null)
    try { setImportRes((await api.post('/knowledge/import', fd)).data) }
    catch (err) { setMsg({ kind: 'error', text: errorMessage(err) }) } finally { setBusy(false) }
  }

  const exportCat = async (cat: string) => {
    try {
      const { data } = await api.get('/knowledge/export', { params: { category: cat } })
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
      const a = Object.assign(document.createElement('a'), { href: url, download: `${cat}-approved.json` })
      a.click(); URL.revokeObjectURL(url)
    } catch (err) { setMsg({ kind: 'error', text: errorMessage(err) }) }
  }

  const writeFiles = async () => {
    try { const { data } = await api.post('/knowledge/export/files'); setMsg({ kind: 'ok', text: `Wrote data/structured: ${Object.entries(data).map(([k, v]) => `${k} ${v}`).join(', ')}` }) }
    catch (err) { setMsg({ kind: 'error', text: errorMessage(err) }) }
  }

  return (
    <>
      <PageHeader title="Upload & import" desc="Manually add approved public documents (e.g. circulars that cannot be crawled) and manage structured JSON." />
      {msg && <div className="mb-4"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <div className="grid gap-4 lg:grid-cols-2">
        <form className="card space-y-3 p-4" onSubmit={upload}>
          <h2 className="text-[14px] font-semibold">Upload PDF document</h2>
          <p className="text-[12.5px] text-body">The file is validated (PDF signature, max 25 MB), stored unchanged and extracted. It enters the verification queue as pending.</p>
          <div><label className="label" htmlFor="file">PDF file</label><input id="file" name="file" type="file" accept="application/pdf" required className="block w-full text-[13px]" /></div>
          <div><label className="label" htmlFor="title">Title</label><input id="title" name="title" required minLength={3} maxLength={300} className="field" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="label" htmlFor="category">Category</label>
              <select id="category" name="category" className="field">{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</select></div>
            <div><label className="label" htmlFor="source_type">Source type</label>
              <select id="source_type" name="source_type" className="field">
                {['manual_upload', 'circular', 'public_document', 'faq', 'pdf'].map((c) => <option key={c} value={c}>{c.replace('_', ' ')}</option>)}
              </select></div>
          </div>
          <div><label className="label" htmlFor="source_url">Official source URL (optional)</label><input id="source_url" name="source_url" type="url" pattern="https://.*" placeholder="https://www.sonalibank.com.bd/..." className="field" /></div>
          <div><label className="label" htmlFor="publication_date">Publication date (only if stated on the document)</label><input id="publication_date" name="publication_date" type="date" className="field" /></div>
          <button className="btn-primary" disabled={busy}>{busy ? 'Uploading…' : 'Upload'}</button>
        </form>
        <div className="space-y-4">
          <form className="card space-y-3 p-4" onSubmit={importJson}>
            <h2 className="text-[14px] font-semibold">Import structured JSON</h2>
            <p className="text-[12.5px] text-body">Records are validated against the knowledge schema; valid records are imported as pending. Unknown values must be null.</p>
            <input name="file" type="file" accept="application/json,.json" required className="block w-full text-[13px]" aria-label="JSON file" />
            <button className="btn-primary" disabled={busy}>Validate and import</button>
            {importRes && (
              <div className="space-y-2">
                <Alert kind={importRes.invalid ? 'info' : 'ok'}>{importRes.imported} imported, {importRes.invalid} invalid.</Alert>
                {importRes.errors.slice(0, 10).map((er) => <div key={er.index} className="text-[12px] text-danger">Record {er.index}: {er.errors.join('; ')}</div>)}
              </div>)}
          </form>
          <div className="card space-y-3 p-4">
            <h2 className="text-[14px] font-semibold">Export approved records</h2>
            <div className="flex flex-wrap gap-2">
              {['deposit', 'loan', 'service', 'branch', 'atm', 'faq', 'policy'].map((c) => <button key={c} className="btn-outline h-8 capitalize" onClick={() => exportCat(c)}>{c}</button>)}
            </div>
            <button className="btn-ghost" onClick={writeFiles}>Write all to data/structured</button>
          </div>
        </div>
      </div>
    </>)
}

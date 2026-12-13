import { Fragment, type ReactNode } from 'react'

/**
 * Minimal, safe Markdown subset renderer for model output (SRS NFR-SEC-15).
 * Produces React elements only; never uses dangerouslySetInnerHTML, so HTML in model output is shown as text.
 * Supports paragraphs, "-"/"*"/"1." lists, **bold**, and [n] citation markers rendered as buttons.
 */
type CiteHandler = (n: number) => void

function inline(text: string, onCite?: CiteHandler, keyBase = ''): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(\*\*[^*]+\*\*|\[\d{1,2}\])/g
  let last = 0
  let m: RegExpExecArray | null
  let i = 0
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const tok = m[0]
    if (tok.startsWith('**')) out.push(<strong key={keyBase + i++} className="font-semibold">{tok.slice(2, -2)}</strong>)
    else {
      const n = Number(tok.slice(1, -1))
      out.push(
        <button key={keyBase + i++} type="button" onClick={() => onCite?.(n)}
          className="mx-0.5 inline-flex h-[18px] min-w-[18px] items-center justify-center rounded bg-brand-soft px-1 align-text-top text-[11px] font-semibold text-brand hover:bg-brand hover:text-white"
          aria-label={`Source ${n}`}>{n}</button>)
    }
    last = m.index + tok.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function Markdown({ text, onCite }: { text: string; onCite?: CiteHandler }) {
  const blocks: ReactNode[] = []
  const lines = text.replace(/\r/g, '').split('\n')
  let list: { ordered: boolean; items: string[] } | null = null
  let para: string[] = []
  const flushPara = () => {
    if (para.length) blocks.push(<p key={'p' + blocks.length} className="my-1.5">{inline(para.join(' '), onCite, 'p' + blocks.length)}</p>)
    para = []
  }
  const flushList = () => {
    if (!list) return
    const Tag = list.ordered ? 'ol' : 'ul'
    blocks.push(
      <Tag key={'l' + blocks.length} className={`my-1.5 space-y-1 pl-5 ${list.ordered ? 'list-decimal' : 'list-disc'}`}>
        {list.items.map((it, j) => <li key={j}>{inline(it, onCite, `l${blocks.length}-${j}`)}</li>)}
      </Tag>)
    list = null
  }
  for (const raw of lines) {
    const line = raw.trim()
    const li = line.match(/^([-*•]|\d+[.)])\s+(.*)$/)
    if (!line) { flushPara(); flushList(); continue }
    if (li) {
      flushPara()
      const ordered = /\d/.test(li[1])
      if (!list || list.ordered !== ordered) { flushList(); list = { ordered, items: [] } }
      list.items.push(li[2])
      continue
    }
    flushList()
    const heading = line.match(/^#{1,4}\s+(.*)$/)
    if (heading) { flushPara(); blocks.push(<p key={'h' + blocks.length} className="mt-2 font-semibold">{inline(heading[1], onCite)}</p>); continue }
    para.push(line)
  }
  flushPara(); flushList()
  return <Fragment>{blocks}</Fragment>
}

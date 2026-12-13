import { useEffect, useMemo, useRef, useState } from 'react'
import { formatTime, t, type Lang } from '../lib/i18n'
import { Markdown } from '../lib/markdown'
import type { ChatMessage, ChatStatus } from '../lib/types'
import { useChat } from './useChat'

const MAX = 1000
const OFFICIAL = /^https:\/\/(www\.)?sonalibank\.com\.bd\//

/** A readable source name: never a raw file name or URL (e.g. "swift_branch.php" becomes "Swift Branch"). */
function friendlyTitle(title: string): string {
  let s = (title || '').trim()
  if (/^https?:\/\//i.test(s)) s = s.replace(/[?#].*$/, '').split('/').filter(Boolean).pop() || ''
  if (/\.(php|html?|aspx?|pdf|jsp)$/i.test(s) || (/^[\w-]+$/.test(s) && /[_-]/.test(s))) {
    s = s.replace(/\.(php|html?|aspx?|pdf|jsp)$/i, '').replace(/[_-]+/g, ' ').trim()
    s = s.replace(/\b\w/g, (c) => c.toUpperCase())
  }
  s = s.split(' | ')[0].replace(/\s*,\s*Sonali Bank (PLC|Limited)$/i, '').trim()
  return s || 'Sonali Bank information'
}

const Icon = {
  chat: <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.9A8 8 0 1 1 21 12Z" /><path d="M8.5 12h.01M12 12h.01M15.5 12h.01" strokeWidth="2.6" /></svg>,
  close: <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M6 6l12 12M18 6 6 18" /></svg>,
  reset: <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5" /></svg>,
  send: <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14M13 6l6 6-6 6" /></svg>,
  up: <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M7 10v11H4V10h3Zm0 0 4-7a2 2 0 0 1 2 2v4h5.5a2 2 0 0 1 2 2.3l-1.2 7A2 2 0 0 1 17.3 21H7" /></svg>,
  down: <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M17 14V3h3v11h-3Zm0 0-4 7a2 2 0 0 1-2-2v-4H5.5a2 2 0 0 1-2-2.3l1.2-7A2 2 0 0 1 6.7 3H17" /></svg>,
}


const STAGE: Record<ChatStatus['stage'], { en: [string, string]; bn: [string, string] }> = {
  searching: { en: ['Searching verified sources', 'Searched verified sources'], bn: ['যাচাইকৃত সূত্র খোঁজা হচ্ছে', 'যাচাইকৃত সূত্র খোঁজা হয়েছে'] },
  reading: { en: ['Reading {n} sources', 'Read {n} sources'], bn: ['{n}টি সূত্র পড়া হচ্ছে', '{n}টি সূত্র পড়া হয়েছে'] },
  writing: { en: ['Writing your answer', 'Wrote the answer'], bn: ['উত্তর লেখা হচ্ছে', 'উত্তর লেখা হয়েছে'] },
  checking: { en: ['Double-checking facts', 'Checked facts'], bn: ['তথ্য মিলিয়ে দেখা হচ্ছে', 'তথ্য মিলিয়ে দেখা হয়েছে'] },
}
const SPIN = ['·', '✢', '✳', '✶', '✻', '✽', '✻', '✶', '✳', '✢']

function stageText(s: ChatStatus, lang: Lang, done: boolean): string {
  return STAGE[s.stage][lang][done ? 1 : 0].replace('{n}', String(s.count ?? ''))
}

function useNow(active: boolean, ms: number): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!active) return
    const id = window.setInterval(() => setNow(Date.now()), ms)
    return () => window.clearInterval(id)
  }, [active, ms])
  return now
}

/** Live progress in the style of Claude Code: a spinning glyph, the current step shimmering, elapsed seconds. */
function Progress({ m, lang }: { m: ChatMessage; lang: Lang }) {
  const now = useNow(true, 120)
  const steps = m.steps?.length ? m.steps : [{ stage: 'searching', at: m.startedAt ?? now } as ChatStatus]
  const cur = steps[steps.length - 1]
  const secs = Math.max(0, Math.floor((now - (m.startedAt ?? now)) / 1000))
  const stepSecs = Math.floor((now - cur.at) / 1000)
  const frame = SPIN[Math.floor(now / 120) % SPIN.length]
  const titles = steps.find((x) => x.stage === 'reading')?.titles ?? []
  return (
    <div className="sbl-fade py-1 text-[13px]" role="status" aria-live="polite">
      <ul className="space-y-1.5">
        {steps.slice(0, -1).map((s) => (
          <li key={s.stage} className="sbl-step flex items-center gap-2 text-muted">
            <span className="w-4 text-center text-[12px] text-brand">✓</span>{stageText(s, lang, true)}
          </li>))}
        <li key={cur.stage} className="sbl-step flex items-center gap-2">
          <span className="w-4 text-center text-[15px] leading-none text-gold" aria-hidden>{frame}</span>
          <span className="sbl-shimmer font-medium">{stageText(cur, lang, false)}…</span>
          <span className="text-[11.5px] text-muted tabular-nums">{secs}s</span>
        </li>
      </ul>
      {titles.length > 0 && (
        <div className="mt-2 ml-6 flex flex-wrap gap-1.5">
          {titles.slice(0, 3).map((t, i) => (
            <span key={t} className="sbl-step max-w-[200px] truncate rounded-full border border-black/[0.06] px-2.5 py-0.5 text-[11.5px] text-muted"
              style={{ animationDelay: `${i * 90}ms` }}>{friendlyTitle(t)}</span>))}
        </div>)}
      {cur.stage === 'writing' && stepSecs >= 15 && (
        <p className="sbl-step mt-2 ml-6 text-[11.5px] leading-snug text-muted">
          {lang === 'bn' ? 'স্থানীয় এআই মডেল যত্ন নিয়ে উত্তর তৈরি করছে, একটু সময় লাগতে পারে।' : 'The on-premise model is composing a careful answer. This can take a little while.'}
        </p>)}
    </div>
  )
}

/** Reveal streamed text word by word at a calm, steady pace (8 to 12 words a second, like ChatGPT or Claude). */
function useTypewriter(text: string, streaming: boolean, animate: boolean): string {
  const [n, setN] = useState(animate ? 0 : text.length)
  const target = useRef({ text, streaming })
  useEffect(() => { target.current = { text, streaming } }, [text, streaming])
  useEffect(() => {
    if (!animate) return
    let raf = 0
    let last = performance.now()
    let words = 0
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000)
      last = now
      const { text: full, streaming: live } = target.current
      const tokens = full.match(/\S+\s*/g) || []
      // while streaming, the last token may be a half-received word: hold it back
      const ready = live && tokens.length && !/\s$/.test(full) ? tokens.length - 1 : tokens.length
      if (words < ready) {
        words = Math.min(ready, words + Math.min(12, 8 + (ready - words) * 0.05) * dt)
        const k = Math.floor(words)
        let end = full.length - full.trimStart().length
        for (let i = 0; i < k; i++) end += tokens[i].length
        setN(end)
      } else if (!live) {
        setN(full.length)
        return
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [animate])
  return animate ? text.slice(0, n) : text
}

function MessageView({ m, lang, onFeedback }: {
  m: ChatMessage; lang: Lang; onFeedback: (id: string, r: 'helpful' | 'not_helpful') => void
}) {
  const [copied, setCopied] = useState(false)
  const [active, setActive] = useState<number | null>(null)
  const [animate] = useState(() => m.role === 'assistant' && !!m.pending && !window.matchMedia('(prefers-reduced-motion: reduce)').matches)
  const shown = useTypewriter(m.content, !!m.pending, animate)
  const msgLang = (m.language as Lang) || lang
  if (m.role === 'user') {
    return (
      <div className="sbl-msg flex justify-end">
        <div className="max-w-[85%] rounded-[20px] rounded-br-md bg-brand px-4 py-2.5 text-[13.5px] leading-relaxed text-white whitespace-pre-wrap break-words">{m.content}</div>
      </div>)
  }
  const cites = m.citations || []
  const typing = shown.length < m.content.length
  const done = !m.pending && !m.error && !typing
  return (
    <div className="sbl-msg max-w-[92%]">
      {shown && m.pending && m.status && (
        <div className="sbl-fade mb-1.5 flex items-center gap-2 px-1 text-[12px] text-muted" role="status">
          <span className="text-gold" aria-hidden>✻</span>
          <span className="sbl-shimmer">{stageText(m.status, lang, false)}…</span>
        </div>)}
      <div className={`rounded-[20px] rounded-bl-md text-[13.5px] leading-relaxed break-words transition-colors duration-300 ${m.error ? 'bg-danger-soft px-4 py-3 text-danger' : shown ? 'bg-[#F2F2F7] px-4 py-3 text-ink' : 'bg-transparent px-1 py-2'}`}
        lang={msgLang} aria-live={m.pending ? 'polite' : undefined} aria-busy={!done}>
        {!shown ? <Progress m={m} lang={lang} /> : <Markdown text={shown} onCite={(n) => setActive(n)} />}
      </div>
      {done && cites.length > 0 && (
        <nav aria-label={t(lang, 'sources')} className="sbl-fade mt-2 flex items-center gap-1.5 overflow-x-auto pb-0.5">
          <span className="shrink-0 pr-0.5 text-[11px] font-semibold text-muted">{t(lang, 'sources')}</span>
          {cites.map((c) => {
            const on = active === c.id
            const cls = `shrink-0 max-w-[190px] truncate rounded-full px-3 py-1 text-[12px] font-medium transition-colors duration-300 ${on ? 'bg-brand text-white' : 'bg-[#F2F2F7] text-ink hover:bg-[#E9E9EE]'}`
            const label = friendlyTitle(c.title)
            return c.url && OFFICIAL.test(c.url)
              ? <a key={c.id} href={c.url} target="_blank" rel="noopener noreferrer" className={cls} title={label}>{label}</a>
              : <span key={c.id} className={cls} title={label}>{label}</span>
          })}
        </nav>)}
      <div className="mt-1 flex items-center gap-1 text-[11px] text-muted">
        <span>{formatTime(m.created_at, lang)}</span>
        {done && m.elapsedMs != null && m.elapsedMs > 1500 && (<>
          <span aria-hidden>·</span>
          <span>{lang === 'bn' ? `${Math.round(m.elapsedMs / 1000)} সেকেন্ডে উত্তর` : `Answered in ${Math.round(m.elapsedMs / 1000)}s`}{m.sourcesRead ? (lang === 'bn' ? ` · ${m.sourcesRead}টি সূত্র` : ` · ${m.sourcesRead} sources`) : ''}</span>
        </>)}
        {done && (<>
          <span aria-hidden>·</span>
          <button className="rounded px-1.5 py-0.5 hover:bg-[#F2F2F7] hover:text-ink"
            onClick={() => { navigator.clipboard.writeText(m.content); setCopied(true); setTimeout(() => setCopied(false), 1500) }}>
            {copied ? t(lang, 'copied') : t(lang, 'copy')}
          </button>
          {m.feedback ? <span className="px-1.5">{t(lang, 'thanks')}</span> : (<>
            <button className="rounded px-1.5 py-0.5 hover:bg-[#F2F2F7] hover:text-brand" onClick={() => onFeedback(m.id, 'helpful')} aria-label={t(lang, 'helpful')}>{Icon.up}</button>
            <button className="rounded px-1.5 py-0.5 hover:bg-[#F2F2F7] hover:text-danger" onClick={() => onFeedback(m.id, 'not_helpful')} aria-label={t(lang, 'notHelpful')}>{Icon.down}</button>
          </>)}
        </>)}
      </div>
    </div>
  )
}

function ChatPanel({ lang, setLang, onClose, phase }: { lang: Lang; setLang: (l: Lang) => void; onClose: () => void; phase: 'closed' | 'open' | 'closing' }) {
  const [input, setInput] = useState('')
  const [note, setNote] = useState(true) // safety note: shown on the first opening, then tucked away
  useEffect(() => { const id = window.setTimeout(() => setNote(false), 4500); return () => window.clearTimeout(id) }, [])
  const chat = useChat(lang)
  const endRef = useRef<HTMLDivElement>(null)
  const taRef = useRef<HTMLInputElement>(null)

  useEffect(() => { if (phase === 'open') taRef.current?.focus() }, [phase])
  const listRef = useRef<HTMLDivElement>(null)
  const hasMessages = chat.messages.length > 0
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [chat.messages])
  useEffect(() => { // follow the text as it types out, unless the reader has scrolled up
    const list = listRef.current
    const box = list?.parentElement
    if (!list || !box) return
    const ro = new ResizeObserver(() => {
      if (box.scrollHeight - box.scrollTop - box.clientHeight < 120) box.scrollTop = box.scrollHeight
    })
    ro.observe(list)
    return () => ro.disconnect()
  }, [hasMessages])

  const errors = useMemo(() => ({ generic: t(lang, 'errorGeneric'), rate: t(lang, 'rateLimited') }), [lang])
  const submit = (text = input) => {
    if (!text.trim() || chat.busy) return
    chat.send(text.slice(0, MAX), errors)
    setInput('')
    taRef.current?.focus()
  }

  return (
    <section id="sbl-chat-panel" data-noscrollbar aria-label={t(lang, 'appName')} lang={lang}
      style={{ fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", Inter, "Noto Sans Bengali", system-ui, sans-serif' }}
      aria-hidden={phase !== 'open'}
      className={`${phase === 'closed' ? 'hidden' : phase === 'closing' ? 'sbl-pop-out' : 'sbl-pop'} fixed inset-0 z-50 flex flex-col overflow-hidden bg-white/95 backdrop-blur-xl sm:inset-auto sm:right-6 sm:bottom-24 sm:h-[min(600px,calc(100vh-128px))] sm:w-[380px] sm:rounded-[28px] sm:border sm:border-black/[0.06] sm:shadow-[0_20px_60px_rgba(0,0,0,0.12)]`}>
      <header className="sbl-stagger flex h-16 shrink-0 items-center justify-between gap-2 px-5">
        <div className="flex min-w-0 items-center gap-2.5">
          <h1 className="truncate text-[16px] font-semibold tracking-[-0.01em] text-ink">{lang === 'bn' ? 'সোনালী সহায়ক' : 'Sonali Assistant'}</h1>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <div role="radiogroup" aria-label={t(lang, 'language')} className="flex rounded-[100px] bg-[#F2F2F7] p-0.5 text-[11.5px] font-semibold">
            {(['en', 'bn'] as Lang[]).map((l) => (
              <button key={l} role="radio" aria-checked={lang === l} onClick={() => setLang(l)}
                className={`rounded-[100px] px-2.5 py-1 ${lang === l ? 'bg-white text-brand shadow-sm' : 'text-muted hover:text-ink'}`}>
                {l === 'en' ? 'EN' : 'বাং'}
              </button>))}
          </div>
          {chat.messages.length > 0 && (
            <button className="flex h-8 w-8 items-center justify-center rounded-full text-muted hover:bg-[#F2F2F7] hover:text-ink"
              onClick={() => chat.reset()} aria-label={t(lang, 'newChat')} title={t(lang, 'newChat')}>{Icon.reset}</button>)}
          <button className="flex h-8 w-8 items-center justify-center rounded-full text-muted hover:bg-[#F2F2F7] hover:text-ink"
            onClick={onClose} aria-label={t(lang, 'close')}>{Icon.close}</button>
        </div>
      </header>

      <div className="relative flex min-h-0 flex-1 flex-col">
        <div className="sbl-stagger flex-1 overflow-y-auto px-5 py-4" style={{ animationDelay: '60ms' }}>
          {chat.messages.length === 0 ? (
            <div>
              <h2 className="pt-6 text-[26px] leading-tight font-bold tracking-[-0.02em] text-ink">{t(lang, 'welcomeTitle')}</h2>
              <p className="mt-2 text-[14px] leading-relaxed text-muted">{t(lang, 'welcomeBody')}</p>
            </div>
          ) : (
            <div ref={listRef} className="space-y-4">
              {chat.messages.map((m) => <MessageView key={m.clientKey ?? m.id} m={m} lang={lang} onFeedback={chat.feedback} />)}
              <div ref={endRef} />
            </div>)}
        </div>

        <form className="sbl-stagger shrink-0 px-4 pt-2 pb-3" style={{ animationDelay: '120ms' }} onSubmit={(e) => { e.preventDefault(); submit() }}>
          <label htmlFor="composer" className="sr-only">{t(lang, 'placeholder')}</label>
          <div className="flex items-center gap-2">
            <input id="composer" ref={taRef} type="text" value={input} maxLength={MAX} lang={lang} autoComplete="off"
              enterKeyHint="send" onChange={(e) => setInput(e.target.value)} placeholder={t(lang, 'placeholder')}
              className="h-11 min-w-0 flex-1 rounded-[100px] bg-[#F2F2F7] px-5 text-[14px] text-ink transition-colors duration-300 placeholder:text-[#9A9CA5] focus:bg-[#E9E9EE]"
              style={{ outline: 'none', boxShadow: 'none' }} />
            {chat.busy
              ? <button type="button" className="h-11 rounded-full border border-black/[0.06] px-4 text-[14px] font-semibold text-ink hover:bg-[#F2F2F7]" onClick={chat.stop}>{t(lang, 'stop')}</button>
              : <button type="submit" disabled={!input.trim()} aria-label={t(lang, 'send')}
                  className="flex h-11 items-center gap-1.5 rounded-full bg-brand px-4 text-[14px] font-semibold text-white transition-colors hover:bg-brand-hover disabled:opacity-40">
                  {t(lang, 'send')}{Icon.send}
                </button>}
          </div>
          <div className={`grid transition-all duration-700 ease-[cubic-bezier(.32,.72,0,1)] ${note ? 'mt-2 grid-rows-[1fr] opacity-100' : 'mt-0 grid-rows-[0fr] opacity-0'}`} aria-hidden={!note}>
            <p className="sbl-note-in overflow-hidden text-center text-[11px] text-muted">{t(lang, 'disclaimer')}</p>
          </div>
        </form>

      </div>
    </section>
  )
}

/** Public page: only a floating launcher; the chat opens in a compact panel. */
export default function ChatPage() {
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem('sbl_lang') as Lang) || 'en')
  const [phase, setPhase] = useState<'closed' | 'open' | 'closing'>('closed')
  const [mounted, setMounted] = useState(false) // keep the conversation after the first open
  const launcherRef = useRef<HTMLButtonElement>(null)
  const open = phase === 'open'

  const show = () => { setMounted(true); setPhase('open') }
  const hide = () => {
    setPhase('closing')
    window.setTimeout(() => setPhase((p) => (p === 'closing' ? 'closed' : p)), 280)
    launcherRef.current?.focus()
  }

  useEffect(() => { localStorage.setItem('sbl_lang', lang); document.documentElement.lang = lang }, [lang])
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') hide() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  return (
    <div className="min-h-full bg-white">
      {mounted && <ChatPanel lang={lang} setLang={setLang} onClose={hide} phase={phase} />}
      {phase === 'closed' && (
        <button onClick={show} lang="bn"
          className="sbl-float fixed right-[92px] bottom-[34px] z-50 rounded-full bg-white px-4 py-2 text-[13.5px] font-medium text-ink shadow-[0_6px_24px_rgba(0,0,0,0.10)] ring-1 ring-black/[0.05]">
          <span className="font-semibold text-brand">সোনালী</span> · আমাকে জিজ্ঞেস করুন
        </button>)}
      <button ref={launcherRef} onClick={() => (open ? hide() : show())}
        aria-expanded={open} aria-controls="sbl-chat-panel" aria-label={open ? t(lang, 'close') : t(lang, 'appName')}
        className={`fixed right-6 bottom-6 z-50 h-14 w-14 items-center justify-center rounded-full bg-brand text-white shadow-[0_8px_24px_rgba(15,76,58,0.35)] transition-transform duration-300 ease-[cubic-bezier(.32,.72,0,1)] hover:scale-105 hover:bg-brand-hover active:scale-95 ${open ? 'hidden sm:flex' : 'flex'}`}>
        <span key={open ? 'x' : 'c'} className="sbl-icon">{open ? Icon.close : Icon.chat}</span>
      </button>
    </div>
  )
}

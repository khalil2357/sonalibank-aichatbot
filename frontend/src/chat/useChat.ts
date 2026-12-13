import { useCallback, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { ChatMessage, ChatResponse, ChatStatus, Conversation } from '../lib/types'
import type { Lang } from '../lib/i18n'

const uid = () => Math.random().toString(36).slice(2)

/** Parses an SSE stream from POST /chat/stream. The validated `final` event always replaces the draft. */
async function streamChat(body: object, signal: AbortSignal, onDelta: (t: string) => void,
  onStatus: (s: Omit<ChatStatus, 'at'>) => void): Promise<ChatResponse> {
  const res = await fetch('/api/v1/chat/stream', {
    method: 'POST', credentials: 'same-origin', signal,
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' }, body: JSON.stringify(body),
  })
  if (!res.ok || !res.body) {
    const err = new Error(String(res.status)) as Error & { status?: number }
    err.status = res.status
    throw err
  }
  const reader = res.body.getReader()
  const dec = new TextDecoder()
  let buf = ''
  let final: ChatResponse | null = null
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    let idx
    while ((idx = buf.indexOf('\n\n')) >= 0) {
      const raw = buf.slice(0, idx)
      buf = buf.slice(idx + 2)
      const ev = /^event: (.*)$/m.exec(raw)?.[1]
      const data = /^data: (.*)$/m.exec(raw)?.[1]
      if (!data) continue
      const parsed = JSON.parse(data)
      if (ev === 'delta') onDelta(parsed.text)
      else if (ev === 'status') onStatus(parsed)
      else if (ev === 'final') final = parsed as ChatResponse
    }
  }
  if (!final) throw new Error('stream ended without final answer')
  return final
}

export function useChat(lang: Lang) {
  const qc = useQueryClient()
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [busy, setBusy] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  const history = useQuery({
    queryKey: ['chat-history'],
    queryFn: async () => (await api.get<Conversation[]>('/chat/history')).data,
    staleTime: 30_000,
  })

  const open = useCallback((c: Conversation) => {
    abortRef.current?.abort()
    setConversationId(c.id)
    setMessages(c.messages.map((m) => ({ ...m, role: m.role as 'user' | 'assistant' })))
  }, [])

  const reset = useCallback(() => {
    abortRef.current?.abort()
    setConversationId(null)
    setMessages([])
  }, [])

  const send = useCallback(async (text: string, errors: { generic: string; rate: string }) => {
    const q = text.trim()
    if (!q || busy) return
    const now = new Date().toISOString()
    const draftId = uid()
    setMessages((m) => [...m, { id: uid(), role: 'user', content: q, created_at: now },
      { id: draftId, clientKey: draftId, role: 'assistant', content: '', created_at: now, pending: true, startedAt: Date.now(), steps: [] }])
    setBusy(true)
    const ctl = new AbortController()
    abortRef.current = ctl
    try {
      const final = await streamChat({ message: q, language: lang, conversation_id: conversationId ?? undefined },
        ctl.signal, (delta) => setMessages((m) => m.map((x) => x.id === draftId ? { ...x, content: x.content + delta } : x)),
        (st) => setMessages((m) => m.map((x) => {
          if (x.id !== draftId) return x
          const s: ChatStatus = { ...st, at: Date.now() }
          return { ...x, status: s, steps: [...(x.steps || []), s], sourcesRead: st.count ?? x.sourcesRead }
        })))
      setConversationId(final.conversation_id)
      setMessages((m) => m.map((x) => x.id === draftId ? {
        id: final.message_id || draftId, clientKey: draftId, role: 'assistant', content: final.answer, created_at: new Date().toISOString(),
        language: final.language, citations: final.citations,
        startedAt: x.startedAt, elapsedMs: x.startedAt ? Date.now() - x.startedAt : undefined, sourcesRead: x.sourcesRead,
      } : x))
      qc.invalidateQueries({ queryKey: ['chat-history'] })
    } catch (e) {
      if ((e as Error).name === 'AbortError') {
        setMessages((m) => m.filter((x) => x.id !== draftId))
      } else {
        const status = (e as { status?: number }).status
        setMessages((m) => m.map((x) => x.id === draftId ? { ...x, pending: false, error: true,
          content: status === 429 ? errors.rate : errors.generic } : x))
      }
    } finally {
      setBusy(false)
      abortRef.current = null
    }
  }, [busy, conversationId, lang, qc])

  const stop = useCallback(() => abortRef.current?.abort(), [])

  const remove = useCallback(async (id?: string) => {
    await api.delete('/chat/history', { params: id ? { conversation_id: id } : {} })
    if (!id || id === conversationId) reset()
    qc.invalidateQueries({ queryKey: ['chat-history'] })
  }, [conversationId, qc, reset])

  const feedback = useCallback(async (messageId: string, rating: 'helpful' | 'not_helpful') => {
    await api.post('/chat/feedback', { message_id: messageId, rating })
    setMessages((m) => m.map((x) => x.id === messageId ? { ...x, feedback: rating } : x))
  }, [])

  return { conversationId, messages, busy, history, send, stop, open, reset, remove, feedback }
}

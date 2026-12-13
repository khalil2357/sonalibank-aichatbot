export interface Citation {
  id: number; title: string; url: string | null; category: string
  last_verified_at: string | null; publication_date?: string | null; excerpt: string
}
export interface ChatResponse {
  answer: string; language: 'en' | 'bn'; intent: string; citations: Citation[]; last_verified: string | null
  refused: boolean; conversation_id: string | null; message_id: string | null; cached: boolean
  timings: Record<string, number>
}
export interface ChatMessage {
  clientKey?: string // stable React key while the server id replaces the draft id
  id: string; role: 'user' | 'assistant'; content: string; created_at: string
  language?: string | null; citations?: Citation[]; pending?: boolean; error?: boolean; feedback?: string
  /** live progress reported by the server while the answer is prepared */
  status?: ChatStatus; steps?: ChatStatus[]; startedAt?: number; elapsedMs?: number; sourcesRead?: number
}

export interface ChatStatus { stage: 'searching' | 'reading' | 'writing' | 'checking'; count?: number; titles?: string[]; at: number }
export interface Conversation { id: string; title: string | null; created_at: string; updated_at: string; messages: ChatMessage[] }

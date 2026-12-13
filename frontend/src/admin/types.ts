export interface Doc {
  id: string; category: string; title: string; description: string | null; source_url: string | null; source_type: string
  language: string; status: string; current_version: number; approved_version: number | null; has_pending_version: boolean
  publication_date: string | null; collected_at: string; last_verified_at: string | null; verified_by: string | null
  rejection_reason: string | null; flags: Record<string, unknown>; extraction_status?: string | null
  chunk_count?: number | null; record_count?: number | null
}
export interface Version {
  version: number; content_hash: string; raw_path: string | null; extraction_status: string; extraction_error: string | null
  created_at: string; char_count: number; text?: string | null
}
export const CATEGORIES = ['deposit', 'loan', 'service', 'branch', 'atm', 'faq', 'policy', 'general']

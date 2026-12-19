import type { ConversationSummary, Hotspot, Msg, RiskCase, Source, Transcript, VisualGuideData } from './types'
import { voiceEngine } from './speech/engineInfo'

const BASE = ((import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(public status: number, msg: string, public code?: 'network' | 'server' | 'busy' | 'generic') { super(msg) }
}

export function clientId(): string {
  try {
    let id = localStorage.getItem('annadaatha-client')
    if (!id || !/^[A-Za-z0-9_-]{8,64}$/.test(id)) { id = (crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36)).replace(/[^A-Za-z0-9_-]/g, ''); localStorage.setItem('annadaatha-client', id) }
    return id
  } catch { return memoryId }
}
const memoryId = Math.random().toString(36).slice(2).padEnd(12, 'x')

async function req(path: string, init?: RequestInit): Promise<Response> {
  let res: Response
  const headers = new Headers(init?.headers); headers.set('X-Client-Id', clientId())
  try { res = await fetch(BASE + path, { ...init, headers }) }
  catch (e) { if ((e as { name?: string })?.name === 'AbortError') throw e; throw new ApiError(0, 'Cannot reach the server. Please check your internet connection or try again in a moment.', 'network') }
  if (!res.ok) {
    let detail = ''
    try { const j = await res.json(); detail = typeof j?.detail === 'string' ? j.detail : j?.message ?? '' } catch { /* ignore */ }
    throw new ApiError(res.status, detail || (res.status >= 500 ? 'The service is temporarily unavailable. Please try again.' : `Request failed (${res.status}).`),
      res.status === 503 && /busy/i.test(detail) ? 'busy' : res.status >= 500 ? 'server' : 'generic')
  }
  return res
}
const json = (body: unknown): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

const pick = (o: any, ...keys: string[]): any => { for (const k of keys) if (o?.[k] !== undefined && o?.[k] !== null) return o[k] }
const toSources = (raw: any): Source[] => (Array.isArray(raw) ? raw : []).map((s: any) =>
  typeof s === 'string' ? { label: s } : { label: String(pick(s, 'title', 'name', 'source', 'document', 'file') ?? 'Source'), url: pick(s, 'url', 'link') })
const rid = () => Math.random().toString(36).slice(2)

function toVisual(raw: any): VisualGuideData | null {
  if (!raw || typeof raw !== 'object') return null
  if (raw.mode === 'plot_plan' && Array.isArray(raw.zones) && raw.zones.length >= 2) {
    return {
      mode: 'plot_plan',
      title: String(raw.title ?? 'Farm Layout Plan'),
      dimensions: String(raw.dimensions ?? ''),
      zones: raw.zones.map((z: any) => ({
        name: String(z?.name ?? ''),
        share: Number(z?.share) || 20,
        area: String(z?.area ?? ''),
        tip: String(z?.tip ?? ''),
        kind: ['main', 'veg', 'border', 'soil'].includes(z?.kind) ? z.kind : 'main',
        crop_icon: typeof z?.crop_icon === 'string' ? z.crop_icon : undefined,
      })),
    }
  }
  const items = raw.scenes ?? raw.steps
  if ((raw.mode === 'video_guide' || raw.mode === 'field_steps') && Array.isArray(items) && items.length >= 2) {
    return {
      mode: 'video_guide',
      title: String(raw.title ?? 'Field Video Guide'),
      crop_name: String(raw.crop_name ?? ''),
      plant_form: ['grain', 'bush', 'tall', 'root', 'broadleaf'].includes(raw.plant_form) ? raw.plant_form : 'broadleaf',
      scenes: items.map((s: any) => ({
        heading: String(s?.heading ?? s?.title ?? ''),
        caption: String(s?.caption ?? s?.detail ?? ''),
        plant_health: ['healthy', 'yellowing', 'spotted', 'wilting', 'pests'].includes(s?.plant_health) ? s.plant_health : 'healthy',
        soil_state: ['moist', 'dry', 'waterlogged', 'raised_bed'].includes(s?.soil_state) ? s.soil_state : 'moist',
        action: ['inspect', 'drain', 'irrigate', 'spray', 'soil_test', 'compost', 'prune', 'harvest'].includes(s?.action) ? s.action : 'inspect',
        badge: String(s?.badge ?? s?.heading ?? s?.title ?? ''),
      })),
    }
  }
  return null
}

export interface TtsLang { available: boolean; verified: 'verified' | 'unverified' | 'running' | 'failed'; reason?: string }
export interface TtsLatency { samples: number; fixedMs: number; msPerChar: number }
export interface TtsStatus { engine?: string; languages: Record<string, TtsLang>; latency: TtsLatency | null }
const parseLatency = (l: any): TtsLatency | null => (l && typeof l.fixed_ms === 'number' && typeof l.ms_per_char === 'number' ? { samples: Number(l.samples) || 0, fixedMs: l.fixed_ms, msPerChar: l.ms_per_char } : null)

export const api = {
  async health(): Promise<boolean> { try { await req('/api/health'); return true } catch { return false } },

  async ttsStatus(): Promise<TtsStatus | null> {
    try {
      const j: any = await (await req('/api/tts/status')).json()
      const languages: Record<string, TtsLang> = {}
      for (const [k, v] of Object.entries<any>(j?.languages ?? {})) languages[k] = { available: v?.available === true, verified: (v?.verified ?? 'unverified') as TtsLang['verified'], reason: v?.reason || undefined }
      return { engine: j?.engine, languages, latency: parseLatency(j?.latency) }
    } catch { return null }
  },

  async ttsProbe(language: string): Promise<void> { await req('/api/tts/probe', json({ language })) },

  ttsCancel(session: string): void { try { void fetch(BASE + '/api/tts/cancel', { ...json({ session }), keepalive: true }).catch(() => {}) } catch { /* ignore */ } },

  metrics(m: Record<string, unknown>): void { try { void fetch(BASE + '/api/metrics', json(m)).catch(() => {}) } catch { /* ignore */ } },

  async chat(message: string, conversationId: string | null, language: string, detectedLanguage?: string): Promise<{ msg: Msg; conversationId: string | null }> {
    const j: any = await (await req('/api/chat', json({ text: message, conversation_id: conversationId, language, detected_language: detectedLanguage ?? null }))).json()
    const text = pick(j, 'response', 'answer', 'reply', 'message')
    if (typeof text !== 'string') throw new ApiError(502, 'The assistant sent an unexpected reply. Please try again.')
    const cid = pick(j, 'conversation_id', 'conversationId', 'id')
    return { conversationId: cid != null ? String(cid) : conversationId, msg: {
      id: rid(), role: 'assistant', text, language: pick(j, 'response_language', 'language', 'lang'), responseLanguage: pick(j, 'response_language', 'language'),
      speechChunks: (Array.isArray(j?.speech_chunks) ? j.speech_chunks : []).filter((x: unknown) => typeof x === 'string' && x.trim()),
      sources: toSources(pick(j, 'sources', 'references', 'citations')),
      mode: typeof j?.mode === 'string' ? j.mode : undefined,
      closing: ['ask', 'clarify', 'closed', 'continue'].includes(j?.closing) ? j.closing : undefined, signature: typeof j?.signature === 'string' ? j.signature : undefined,
      closingWords: j?.closing_words && typeof j.closing_words.yes === 'string' && typeof j.closing_words.no === 'string' ? { yes: j.closing_words.yes, no: j.closing_words.no } : undefined,
      followUps: (pick(j, 'follow_up_questions', 'followups', 'follow_ups', 'suggestions') ?? []).filter((x: unknown) => typeof x === 'string'),
      visual: toVisual(j?.visual) } }
  },

  async transcribe(audio: Blob, language: string, expect?: 'yes_no'): Promise<Transcript> {
    if (!language || language === 'auto') throw new ApiError(0, 'A language must be selected before speaking.')
    const fd = new FormData(); fd.append('audio', audio, audio.type.includes('mp4') ? 'speech.mp4' : 'speech.webm'); fd.append('language', language)
    if (expect) fd.append('expect', expect)
    const j: any = await (await req('/api/transcribe', { method: 'POST', body: fd })).json()
    const num = (v: unknown) => (typeof v === 'number' && isFinite(v) ? v : null)
    return { text: String(pick(j, 'text', 'transcript', 'transcription') ?? '').trim(),
      selectedLanguage: j?.selected_language ?? null, detectedLanguage: j?.detected_language ?? null, languageForced: j?.language_forced === true || j?.forced === true,
      transcriptConfidence: num(j?.transcript_confidence), languageConfidence: num(j?.language_confidence), languageMismatch: j?.language_mismatch ?? null,
      closingAnswer: j?.closing_answer === 'yes' || j?.closing_answer === 'no' ? j.closing_answer : null,
      uncertain: pick(j, 'uncertain', 'low_confidence') === true, reason: j?.reason ?? null, message: j?.message ?? null,
      uncertainReasons: Array.isArray(j?.uncertain_reasons) ? j.uncertain_reasons.filter((x: unknown) => typeof x === 'string') : [] }
  },

  async speak(text: string, language: string, session?: string, signal?: AbortSignal): Promise<Blob> {
    const res = await req('/api/tts', { ...json({ text, language, session: session ?? null }), signal })
    const blob = await res.blob()
    if (blob.size < 44) throw new ApiError(502, 'The voice returned no audio.')
    const engine = res.headers?.get?.('X-TTS-Engine')
    if (engine) voiceEngine.set({ engine, language, fallback: res.headers.get('X-TTS-Fallback') ?? undefined })
    return blob
  },

  async conversations(): Promise<ConversationSummary[]> {
    const j: any = await (await req('/api/conversations')).json()
    const list: any[] = Array.isArray(j) ? j : pick(j, 'conversations', 'items') ?? []
    return list.map(c => ({ id: String(pick(c, 'id', 'conversation_id')), title: String(pick(c, 'title', 'first_message', 'preview') ?? 'Conversation'),
      when: pick(c, 'updated', 'updated_at', 'created_at', 'timestamp') }))
  },

  async conversation(id: string): Promise<Msg[]> {
    const j: any = await (await req(`/api/conversations/${encodeURIComponent(id)}`)).json()
    const list: any[] = pick(j, 'messages', 'history') ?? (Array.isArray(j) ? j : [])
    return list.map(m => ({ id: rid(), role: pick(m, 'role') === 'user' ? 'user' : 'assistant',
      text: String(pick(m, 'text', 'content', 'message') ?? ''), language: pick(m, 'lang', 'language'), sources: toSources(pick(m, 'sources')) }))
  },

  async remove(id: string): Promise<void> { await req(`/api/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' }) },

  // --- PS-02 Early Crop Stress & Risk Intelligence ---
  async screenCrop(form: FormData): Promise<RiskCase> {
    return (await req('/api/screen', { method: 'POST', body: form })).json()
  },

  async cases(status?: string): Promise<RiskCase[]> {
    const qs = status ? `?status=${encodeURIComponent(status)}` : ''
    const j: any = await (await req(`/api/cases${qs}`)).json()
    return Array.isArray(j?.cases) ? j.cases : []
  },

  async reviewCase(caseId: string, body: { expert_label: string; expert_notes?: string; reviewed_by?: string; status?: string }): Promise<RiskCase> {
    return (await req(`/api/cases/${encodeURIComponent(caseId)}/review`, json(body))).json()
  },

  async addFollowUp(caseId: string, body: { outcome: string; notes?: string }): Promise<RiskCase> {
    return (await req(`/api/cases/${encodeURIComponent(caseId)}/followup`, json(body))).json()
  },

  async hotspots(): Promise<Hotspot[]> {
    const j: any = await (await req('/api/hotspots')).json()
    return Array.isArray(j?.hotspots) ? j.hotspots : []
  },
}
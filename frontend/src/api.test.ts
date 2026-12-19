// MOCKED fetch: verifies exactly what the browser puts on the wire. Not a test of the real backend (see backend/test_phase2.py for the server side).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'

const ok = (body: unknown, init: ResponseInit = {}) => new Response(typeof body === 'string' || body instanceof Blob ? (body as BodyInit) : JSON.stringify(body), { status: 200, ...init })
afterEach(() => vi.unstubAllGlobals())
const LANGS = ['en', 'hi', 'te', 'ta', 'kn', 'ml']

describe('/api/transcribe', () => {
  it('sends the SELECTED language for all six languages and never "auto"', async () => {
    for (const l of LANGS) {
      const f = vi.fn(async () => ok({ text: 'x', language: l, forced: true, uncertain: false })); vi.stubGlobal('fetch', f)
      await api.transcribe(new Blob(['a'], { type: 'audio/webm' }), l)
      const fd = (f.mock.calls[0] as unknown as [string, RequestInit])[1].body as FormData; expect(fd.get('language')).toBe(l)
    }
    await expect(api.transcribe(new Blob(['a']), 'auto')).rejects.toThrow(); await expect(api.transcribe(new Blob(['a']), '')).rejects.toThrow()
  })
  it('keeps the language concepts apart and does not invent confidence', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ok({ text: 'నా వరి', language: 'te', selected_language: 'te', detected_language: 'ta', language_forced: true, forced: true, confidence: null, transcript_confidence: 0.31, language_confidence: null, language_mismatch: 'ta', uncertain: true })))
    const r = await api.transcribe(new Blob(['a']), 'te')
    expect(r).toMatchObject({ selectedLanguage: 'te', detectedLanguage: 'ta', languageForced: true, transcriptConfidence: 0.31, languageConfidence: null, languageMismatch: 'ta', uncertain: true })
    vi.stubGlobal('fetch', vi.fn(async () => ok({ text: 'x', language: 'te', forced: true, uncertain: false })))
    expect((await api.transcribe(new Blob(['a']), 'te')).transcriptConfidence).toBeNull()      // absent -> null, not 1.0
  })
})

describe('/api/chat', () => {
  it('sends the selected language and returns the response language + speech chunks for TTS', async () => {
    const f = vi.fn(async () => ok({ conversation_id: 'c1', reply: 'ఉత్తరం.', language: 'te', response_language: 'te', speech_chunks: ['ఉత్తరం.', ' '] })); vi.stubGlobal('fetch', f)
    const r = await api.chat('నా వరి', null, 'te', 'ta')
    const body = JSON.parse((f.mock.calls[0] as unknown as [string, RequestInit])[1].body as string)
    expect(body).toMatchObject({ language: 'te', detected_language: 'ta' }); expect(r.msg.responseLanguage).toBe('te'); expect(r.msg.language).toBe('te'); expect(r.msg.speechChunks).toEqual(['ఉత్తరం.'])
  })
})

describe('TTS calls', () => {
  it('speak() posts text, language and session; rejects an empty audio body', async () => {
    const f = vi.fn(async () => ok('x'.repeat(200))); vi.stubGlobal('fetch', f)
    await api.speak('నమస్తే', 'te', 'sess1'); expect(JSON.parse((f.mock.calls[0] as unknown as [string, RequestInit])[1].body as string)).toEqual({ text: 'నమస్తే', language: 'te', session: 'sess1' })
    vi.stubGlobal('fetch', vi.fn(async () => ok('x'))); await expect(api.speak('a', 'te')).rejects.toThrow(/no audio/)
  })
  it('ttsStatus() exposes per-language verified state and the measured latency', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ok({ engine: 'mithi', languages: { te: { available: true, verified: 'verified' }, ta: { available: true } }, latency: { samples: 6, fixed_ms: 900, ms_per_char: 20 } })))
    const s = (await api.ttsStatus())!; expect(s.languages.te.verified).toBe('verified'); expect(s.languages.ta.verified).toBe('unverified'); expect(s.latency).toEqual({ samples: 6, fixedMs: 900, msPerChar: 20 })
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('down') })); expect(await api.ttsStatus()).toBeNull()
  })
})

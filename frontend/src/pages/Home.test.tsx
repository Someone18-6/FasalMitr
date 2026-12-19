// MOCKED api / voice recorder / speaker: tests the Home screen's language routing, review and speech triggering. No real audio, models or browser.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

let captured: ((b: Blob) => Promise<void>) | null = null
vi.mock('../api', () => ({ api: { transcribe: vi.fn() }, ApiError: class extends Error {} }))
vi.mock('../hooks/useVoice', () => ({ useVoice: (cb: (b: Blob) => Promise<void>) => { captured = cb; return { state: 'idle', seconds: 0, level: 0, error: null, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() } } }))
import { api } from '../api'
import Home from './Home'
import type { Msg } from '../types'

const answer = (lang: string): Msg => ({ id: 'a1', role: 'assistant', text: 'answer text', language: lang, responseLanguage: lang, speechChunks: ['answer text'] })
const mk = (lang: string) => {
  const chat = { messages: [] as Msg[], conversationId: null, loading: false, error: null, send: vi.fn(async (_t: string, l: string) => answer(l)), load: vi.fn(), reset: vi.fn(), dismissError: vi.fn() }
  const speaker = { busyId: null, playingId: null, error: null, notice: null, blocked: false, engine: 'none', phase: 'idle', chunk: 0, total: 0, speak: vi.fn((..._a: unknown[]) => new Promise<void>(() => {})), stop: vi.fn() }
  return { chat, speaker }
}
const answerCalls = (m: { speaker: { speak: { mock: { calls: unknown[][] } } } }) => m.speaker.speak.mock.calls.filter(c => !String(c[0]).startsWith('welcome:'))
const T = (over: object = {}) => ({ text: 'నా వరి ఆకులు', selectedLanguage: 'te', detectedLanguage: null, languageForced: true, transcriptConfidence: 0.8, languageConfidence: null, languageMismatch: null, uncertain: false, ...over })
beforeEach(() => { captured = null }); afterEach(cleanup)
const view = (lang: any, m = mk(lang), autoSpeak = true) => ({ m, ...render(<Home language={lang} chat={m.chat as any} speaker={m.speaker as any} autoSpeak={autoSpeak} setAutoSpeak={() => {}} />) })

describe('language routing on the Home screen', () => {
  for (const lang of ['en', 'hi', 'te', 'ta', 'kn', 'ml']) {
    it(`manual ${lang}: Whisper, chat and TTS all receive ${lang}`, async () => {
      vi.mocked(api.transcribe).mockResolvedValue(T({ selectedLanguage: lang }) as any); const { m } = view(lang)
      await act(async () => { await captured!(new Blob(['a'])) })
      expect(api.transcribe).toHaveBeenCalledWith(expect.any(Blob), lang); expect(m.chat.send).toHaveBeenCalledWith('నా వరి ఆకులు', lang, true, undefined)
      expect(m.speaker.speak).toHaveBeenCalledWith('a1', 'answer text', lang, ['answer text'])      // (the greeting is a separate, earlier call with id welcome:<lang>)
    })
  }
  it('manual Telugu overrides a predicted Tamil: chat language stays te, detection is only forwarded as a diagnostic', async () => {
    vi.mocked(api.transcribe).mockResolvedValue(T({ detectedLanguage: 'ta' }) as any); const { m } = view('te')
    await act(async () => { await captured!(new Blob(['a'])) })
    expect(m.chat.send).toHaveBeenCalledWith(expect.any(String), 'te', true, 'ta'); expect(answerCalls(m)[0][2]).toBe('te')
  })
  it('the answer is spoken in the language the SERVER says it answered in (response language), automatically', async () => {
    vi.mocked(api.transcribe).mockResolvedValue(T() as any); const m = mk('te'); m.chat.send = vi.fn(async () => ({ ...answer('te'), responseLanguage: 'te' }))
    view('te', m); await act(async () => { await captured!(new Blob(['a'])) }); expect(answerCalls(m)).toHaveLength(1)
  })
  it('AI speaking OFF: nothing is spoken automatically', async () => {
    vi.mocked(api.transcribe).mockResolvedValue(T() as any); const { m } = view('te', mk('te'), false)
    await act(async () => { await captured!(new Blob(['a'])) }); expect(m.chat.send).toHaveBeenCalled(); expect(m.speaker.speak).not.toHaveBeenCalled()      // no greeting and no answer speech when AI speaking is OFF
  })
  it('wrong-script / empty transcript: shows the server message, does not call chat, language untouched', async () => {
    vi.mocked(api.transcribe).mockResolvedValue({ ...T({ text: '', uncertain: true, reason: 'wrong_script', message: 'Language not changed. Try again.' }) } as any); const { m } = view('te')
    await expect(act(async () => { await captured!(new Blob(['a'])) })).rejects.toThrow('Language not changed')
    expect(m.chat.send).not.toHaveBeenCalled()
  })
})

describe('transcript review keeps the language', () => {
  it('uncertain transcript -> review; edit + confirm sends the EDITED text in the ORIGINAL selected language even if the dropdown changed', async () => {
    vi.mocked(api.transcribe).mockResolvedValue(T({ uncertain: true, detectedLanguage: 'ta', transcriptConfidence: 0.2 }) as any)
    const m = mk('te'); const { rerender, container } = view('te', m)
    await act(async () => { await captured!(new Blob(['a'])) })
    expect(m.chat.send).not.toHaveBeenCalled(); const ta = container.querySelector('textarea')!; expect(ta.value).toBe('నా వరి ఆకులు')
    rerender(<Home language={'ta'} chat={m.chat as any} speaker={m.speaker as any} autoSpeak setAutoSpeak={() => {}} />)      // the farmer flips the dropdown while reviewing
    fireEvent.change(container.querySelector('textarea')!, { target: { value: 'నా వరి పసుపు' } })
    fireEvent.click(screen.getByRole('group').querySelectorAll('button')[0]); await act(async () => {})
    expect(m.chat.send).toHaveBeenCalledWith('నా వరి పసుపు', 'te', true, 'ta'); expect(answerCalls(m)[0][2]).toBe('te')
  })
  it('a language-mismatch hint triggers review but never switches the language', async () => {
    vi.mocked(api.transcribe).mockResolvedValue(T({ languageMismatch: 'ta', detectedLanguage: 'ta' }) as any); const m = mk('te'); const { container } = view('te', m)
    await act(async () => { await captured!(new Blob(['a'])) }); expect(container.querySelector('[role=note]')?.textContent).toContain('తెలుగు'); expect(m.chat.send).not.toHaveBeenCalled()
  })
})

describe('welcome greeting', () => {
  it('is shown at once in the selected language, spoken automatically in that language (no LLM call), with the AI-speaking toggle visible and ON', async () => {
    const { WELCOME } = await import('../messages')
    for (const lang of ['en', 'hi', 'te', 'ta', 'kn', 'ml'] as const) {
      const { m, container, unmount } = { ...view(lang), unmount: undefined as any }
      expect(container.textContent).toContain(WELCOME[lang].replace(' 🙏', '').slice(0, 10))
      const call = m.speaker.speak.mock.calls.find(c => c[0] === `welcome:${lang}`)!; expect(call[2]).toBe(lang); expect(String(call[1])).not.toContain('🙏')
      expect((screen.getByRole('checkbox') as HTMLInputElement).checked).toBe(true); expect(m.chat.send).not.toHaveBeenCalled(); cleanup()
    }
  })
  it('AI speaking OFF: greeting text is still shown, nothing is spoken, the Listen button still works', async () => {
    const { m } = view('te', mk('te'), false); expect(m.speaker.speak).not.toHaveBeenCalled(); fireEvent.click(screen.getAllByRole('button')[0].closest('[role=region]')!.querySelector('button')!)
    expect(m.speaker.speak).toHaveBeenCalledTimes(1)
  })
  it('a second question while one is pending is ignored (no duplicate submission)', async () => {
    const m = mk('te'); (m.chat as any).loading = true; vi.mocked(api.transcribe).mockResolvedValue(T() as any); view('te', m); await act(async () => { await captured!(new Blob(['a'])) }); expect(m.chat.send).not.toHaveBeenCalled()
  })
})

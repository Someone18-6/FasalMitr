import { voiceEngine } from './engineInfo'
// Framework-free speech engine: engine choice, chunk plan, playback queue. Everything that touches the network, <audio> or speechSynthesis is injected,
// so the behaviour (ordering, prefetch, interruption, honest fallback) is unit-tested with fakes. See src/speech/core.test.ts.
export type Verified = 'verified' | 'unverified' | 'running' | 'failed'
export interface ServerLang { available: boolean; verified: Verified; reason?: string }
export interface ServerState { languages: Record<string, ServerLang>; latency: { fixedMs: number; msPerChar: number; samples: number } | null }
export interface Voice { lang: string; name: string }
export type Engine = 'server' | 'browser' | 'none'
export interface Plan { engine: Engine; voice?: Voice; notice?: string }

const primary = (l: string) => l.toLowerCase().replace('_', '-').split('-')[0]

/** A browser voice for EXACTLY this language (te-IN for Telugu...). Never another language: no Hindi or English voice may stand in for Telugu/Tamil/Kannada/Malayalam. */
export function matchVoice(voices: Voice[], language: string): Voice | null {
  const same = voices.filter(v => primary(v.lang) === language)
  return same.find(v => v.lang.toLowerCase().replace('_', '-') === `${language}-in`) ?? same[0] ?? null
}

/** Priority: (1) server with a genuinely verified synthesis, (2) a matching browser voice, (3) server configured but not yet verified: the first REAL chunk is requested directly
 *  (the server validates every synthesis, so a separate probe only added a second full synthesis in front of the answer: it plausibly contributed to the ~58 s first-audio delay seen in client timings; the split was not measured separately), (4) honest "no voice". */
export function chooseEngine(language: string, langName: string, server: ServerState | null, voices: Voice[]): Plan {
  const s = server?.languages?.[language]
  if (s?.available && s.verified === 'verified') return { engine: 'server' }
  const v = matchVoice(voices, language)
  if (v) return { engine: 'browser', voice: v }
  if (s?.available && s.verified !== 'failed') return { engine: 'server' }
  const why = s && !s.available ? (s.reason ? ` (${s.reason})` : '') : s?.verified === 'failed' ? ' (the voice test failed)' : server ? '' : ' (the voice service is not reachable)'
  return { engine: 'none', notice: `Spoken answers in ${langName} are not available on this device or server${why}. The answer is shown as text.` }
}

/** Same sentence-aware splitter as the backend's split_for_speech, for answers that arrive without `speech_chunks` (e.g. loaded from history). */
export function splitForSpeech(raw: string, firstMax = 110, maxLen = 200): string[] {
  const text = raw.replace(/https?:\/\/\S+/g, '').trim()
  const sents = text.split(/(?<=[.!?।॥])\s+|\n+/).map(x => x.trim()).filter(Boolean)
  const pieces: string[] = []
  for (let sn of sents) {
    let lim = pieces.length ? maxLen : firstMax + 30
    while (sn.length > lim) {
      const cut0 = Math.max(...[', ', '، ', ' '].map(sep => sn.lastIndexOf(sep, lim - sep.length)))
      const cut = cut0 > 40 ? cut0 : lim
      pieces.push(sn.slice(0, cut).trim().replace(/^[ ,]+|[ ,]+$/g, '')); sn = sn.slice(cut).trim(); lim = maxLen
    }
    if (sn) pieces.push(sn)
  }
  const chunks: string[] = []
  for (const pc of pieces) {
    if (chunks.length > 1 && chunks[chunks.length - 1].length + 1 + pc.length <= maxLen) chunks[chunks.length - 1] += ' ' + pc
    else if (chunks.length === 1 && chunks[0].length + 1 + pc.length <= firstMax) chunks[0] += ' ' + pc
    else chunks.push(pc)
  }
  return chunks.length ? chunks : text ? [text] : []
}

/** How many server requests to make. Every request may carry a large FIXED cost (measured ~37 s on one Docker setup), so N tiny chunks can be far slower overall.
 *  Unknown or large fixed cost -> two chunks (short first sentence, everything else in one request). Small fixed cost -> sentence chunks. */
export function planChunks(chunks: string[], latency: ServerState['latency']): string[] {
  if (chunks.length <= 2) return chunks
  const sentences = !!latency && latency.samples >= 4 && latency.fixedMs <= 8000
  return sentences ? chunks : [chunks[0], chunks.slice(1).join(' ')]
}

export interface AudioLike { play(): Promise<void>; pause(): void; onended: (() => void) | null; onerror: (() => void) | null }
export interface BrowserHandle { cancel(): void }
export interface PlayerDeps {
  getServerState(): Promise<ServerState | null>
  getVoices(): Promise<Voice[]>
  fetchChunk(text: string, language: string, session: string, signal: AbortSignal): Promise<Blob>
  cancelServer(session: string): void
  createAudio(url: string): AudioLike
  makeUrl(b: Blob): string
  revokeUrl(u: string): void
  /** done(ok, blocked): blocked = the browser refused to speak without a user gesture (autoplay policy), which is not an error. */
  speakBrowser(text: string, voice: Voice, done: (ok: boolean, blocked?: boolean) => void): BrowserHandle
  newSession(): string
  now(): number
  report?(m: Record<string, unknown>): void
}
export type Phase = 'idle' | 'preparing' | 'playing' | 'error'
export interface PlayerState { id: string | null; phase: Phase; engine: Engine; notice: string | null; error: string | null; chunk: number; total: number; /** autoplay was refused: speech needs a tap */ blocked: boolean }
export const IDLE: PlayerState = { id: null, phase: 'idle', engine: 'none', notice: null, error: null, chunk: 0, total: 0, blocked: false }
export const BLOCKED_NOTICE = 'The browser blocked automatic sound. Tap Listen to hear the answer.'

export class SpeechPlayer {
  private run = 0
  private ctl: AbortController | null = null
  private audio: AudioLike | null = null
  private browser: BrowserHandle | null = null
  private session: string | null = null
  private release: (() => void) | null = null
  private cache = new Map<string, Promise<string>>()      // `${lang}|${chunk}` -> blob URL: one request per chunk, instant replays
  state: PlayerState = IDLE
  constructor(private d: PlayerDeps, private onState: (s: PlayerState) => void) {}
  private set(p: Partial<PlayerState>) { this.state = { ...this.state, ...p }; this.onState(this.state) }

  /** Interrupt: stop sound, abort in-flight requests, tell the server to drop queued chunks. Safe to call at any time. */
  stop() {
    this.run++; this.ctl?.abort(); this.ctl = null
    if (this.audio) { this.audio.onended = null; this.audio.onerror = null; try { this.audio.pause() } catch { /* ignore */ } this.audio = null }
    this.browser?.cancel(); this.browser = null
    if (this.session) { this.d.cancelServer(this.session); this.session = null }
    const r = this.release; this.release = null; r?.()
    if (this.state.phase !== 'idle' || this.state.id) this.set({ ...IDLE })
  }
  dispose() { this.stop(); for (const p of this.cache.values()) p.then(u => this.d.revokeUrl(u), () => {}); this.cache.clear() }

  private url(text: string, language: string, session: string, signal: AbortSignal): Promise<string> {
    const key = `${language}|${text}`; const hit = this.cache.get(key); if (hit) return hit
    const p = this.d.fetchChunk(text, language, session, signal).then(b => this.d.makeUrl(b))
    this.cache.set(key, p); p.catch(() => this.cache.delete(key))       // a failed/aborted chunk may be retried later
    return p
  }
  private playUrl(u: string): Promise<'ended' | 'error' | 'blocked' | 'stopped'> {
    return new Promise(res => {
      const a = this.d.createAudio(u); this.audio = a; this.release = () => res('stopped')
      a.onended = () => res('ended'); a.onerror = () => res('error')
      a.play().then(() => { if (this.audio === a && this.state.phase === 'preparing') this.set({ phase: 'playing', engine: 'server' }) }).catch(e => res((e as { name?: string })?.name === 'NotAllowedError' ? 'blocked' : 'error'))
    })
  }

  /** `staticUrl`: a pre-generated clip of exactly this text (greeting, signature closing) shipped with the app. It is played AT ONCE, before the server is even asked for its
   *  voice status, so a fixed sentence never waits for the TTS engine. If the clip does not exist (or cannot be decoded) the normal path below takes over silently. */
  async speak(id: string, text: string, language: string, langName: string, chunks?: string[], staticUrl?: string): Promise<void> {
    this.stop(); const run = this.run; const t0 = this.d.now(); const alive = () => run === this.run
    this.set({ id, phase: 'preparing', engine: 'none', notice: null, error: null, chunk: 0, total: 0, blocked: false })
    if (staticUrl) {
      const r = await this.playUrl(staticUrl); if (!alive()) return
      if (r !== 'error') voiceEngine.set({ engine: 'static', language })
      if (r === 'ended') { this.d.report?.({ voice: 'static', language, playback_ms: Math.round(this.d.now() - t0), total_ms: Math.round(this.d.now() - t0) }); this.set({ ...IDLE }); return }
      if (r === 'blocked') { this.set({ id: null, phase: 'idle', notice: BLOCKED_NOTICE, blocked: true }); return }
      if (r === 'stopped') return
      this.audio = null; this.release = null                 // 'error': no pre-generated clip for this language -> generate it the normal way
    }
    const base = chunks?.length ? chunks : splitForSpeech(text)
    if (!base.length) { this.set({ ...IDLE }); return }
    const ctl = (this.ctl = new AbortController()); const session = (this.session = this.d.newSession())
    const [server, voices] = await Promise.all([this.d.getServerState().catch(() => null), this.d.getVoices().catch(() => [] as Voice[])])
    if (!alive()) return
    const plan = chooseEngine(language, langName, server, voices)
    if (plan.engine === 'none') { this.set({ id: null, phase: 'idle', engine: 'none', notice: plan.notice ?? null }); return }
    if (plan.engine === 'browser') return this.playBrowser(run, id, base, plan.voice!, t0, language)
    const parts = planChunks(base, server?.latency ?? null); this.set({ engine: 'server', total: parts.length })
    const local = new Map<number, Promise<string>>()     // per spoken answer: each chunk is requested ONCE; a failed chunk is skipped, not re-requested
    const fetchAt = (i: number) => (i >= parts.length ? undefined : local.get(i) ?? (local.set(i, this.url(parts[i], language, session, ctl.signal)), local.get(i)))
    const swallow = (p?: Promise<string>) => p?.catch(() => {}); swallow(fetchAt(0)); swallow(fetchAt(1))
    let played = 0, failed = 0, tFirstFetch: number | null = null
    for (let i = 0; i < parts.length; i++) {
      if (!alive()) return
      let u: string
      try { u = await fetchAt(i)!; if (i === 0) tFirstFetch = this.d.now() - t0 }
      catch { if (!alive()) return; failed++; continue }      // one failed chunk does not break the rest of the answer
      if (!alive()) return
      swallow(fetchAt(i + 2)); this.set({ phase: 'playing', chunk: i + 1 })
      if (played === 0) this.d.report?.({ voice: 'server', language, reply_to_first_audio_ms: Math.round(this.d.now() - t0), tts_generation_ms: tFirstFetch !== null ? Math.round(tFirstFetch) : null })
      const r = await this.playUrl(u); if (!alive()) return
      if (r === 'blocked') { this.set({ id: null, phase: 'idle', notice: BLOCKED_NOTICE, blocked: true }); return }
      if (r === 'ended') played++; else failed++
    }
    if (!alive()) return
    if (played > 0) this.d.report?.({ voice: 'server', language, playback_ms: Math.round(this.d.now() - t0), total_ms: Math.round(this.d.now() - t0) })      // only a REAL finished playback is reported (the server records it as playback evidence)
    if (played === 0) this.set({ id: null, phase: 'error', error: 'The voice could not be generated. The answer is shown as text.', notice: null })
    else this.set({ ...IDLE, notice: failed ? 'Part of the answer could not be spoken.' : null })
  }

  private async playBrowser(run: number, id: string, parts: string[], voice: Voice, t0: number, language: string) {
    this.set({ engine: 'browser', total: parts.length, notice: null }); voiceEngine.set({ engine: 'browser', language })
    let first = true
    for (let i = 0; i < parts.length; i++) {
      if (run !== this.run) return
      this.set({ phase: 'playing', chunk: i + 1 })
      if (first) { first = false; this.d.report?.({ voice: 'device', language, reply_to_first_audio_ms: Math.round(this.d.now() - t0) }) }
      const r = await new Promise<{ ok: boolean; blocked: boolean }>(res => { this.release = () => res({ ok: false, blocked: false }); this.browser = this.d.speakBrowser(parts[i], voice, (ok, blocked = false) => res({ ok, blocked })) })
      if (run !== this.run) return
      if (r.blocked) { this.set({ id: null, phase: 'idle', notice: BLOCKED_NOTICE, blocked: true }); return }
      if (!r.ok) { this.set({ id: null, phase: 'error', error: 'The device voice stopped unexpectedly. The answer is shown as text.' }); return }
    }
    if (run === this.run) { this.d.report?.({ voice: 'device', language, playback_ms: Math.round(this.d.now() - t0), total_ms: Math.round(this.d.now() - t0) }); this.set({ ...IDLE }) }
  }
}

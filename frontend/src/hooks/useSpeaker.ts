import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { LANGUAGES } from '../lang'
import { IDLE, SpeechPlayer, type PlayerDeps, type PlayerState, type Voice } from '../speech/core'

/** Browser voices load asynchronously: wait briefly for `voiceschanged`. Always read dynamically, never hard-coded. */
function loadVoices(): Promise<Voice[]> {
  const ss = typeof window !== 'undefined' ? window.speechSynthesis : undefined
  if (!ss) return Promise.resolve([])
  const now = ss.getVoices(); if (now.length) return Promise.resolve(now)
  return new Promise(res => { const done = () => { ss.removeEventListener('voiceschanged', done); res(ss.getVoices()) }; ss.addEventListener('voiceschanged', done); setTimeout(done, 1500) })
}

const makeDeps = (): PlayerDeps => ({
  getServerState: () => api.ttsStatus(),
  getVoices: loadVoices,
  fetchChunk: (text, language, session, signal) => api.speak(text, language, session, signal),
  cancelServer: s => api.ttsCancel(s),
  createAudio: u => new Audio(u) as unknown as ReturnType<PlayerDeps['createAudio']>,
  makeUrl: b => URL.createObjectURL(b),
  revokeUrl: u => URL.revokeObjectURL(u),
  speakBrowser(text, voice, done) {
    const ss = window.speechSynthesis; const u = new SpeechSynthesisUtterance(text)
    const v = ss.getVoices().find(x => x.name === voice.name && x.lang === voice.lang); if (v) u.voice = v
    u.lang = voice.lang; u.onend = () => done(true)
    u.onerror = e => { const err = (e as SpeechSynthesisErrorEvent).error; if (err === 'not-allowed') done(false, true); else done(err === 'interrupted' || err === 'canceled') }
    ss.speak(u); return { cancel: () => ss.cancel() }
  },
  newSession: () => (crypto.randomUUID?.() ?? String(Math.random()).slice(2)).slice(0, 36),
  now: () => performance.now(),
  report: m => api.metrics(m),
})

/** Non-blocking spoken answers. speak() returns at once; audio starts when the FIRST chunk is ready, later chunks are prefetched, and stop() interrupts everything.
 *  Honest engines only: verified server voice -> a browser voice that really matches the language -> text only with a visible notice. */
export function useSpeaker() {
  const [st, setSt] = useState<PlayerState>(IDLE)
  const player = useRef<SpeechPlayer | null>(null)
  if (!player.current) player.current = new SpeechPlayer(makeDeps(), setSt)
  useEffect(() => () => player.current?.dispose(), [])
  const speak = useCallback((id: string, text: string, language: string, chunks?: string[], staticUrl?: string) => {
    const name = LANGUAGES.find(l => l.code === language)?.name ?? language
    return player.current!.speak(id, text, language, name, chunks, staticUrl)
  }, [])
  const stop = useCallback(() => player.current?.stop(), [])
  return useMemo(() => ({
    busyId: st.phase === 'preparing' ? st.id : null,       // text is already visible; audio is being prepared
    playingId: st.phase === 'playing' ? st.id : null,
    error: st.error, notice: st.notice, blocked: st.blocked, engine: st.engine, phase: st.phase, chunk: st.chunk, total: st.total,
    speak, stop,
  }), [st, speak, stop])
}

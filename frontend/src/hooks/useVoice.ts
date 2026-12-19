import { useCallback, useEffect, useRef, useState } from 'react'
import { median, speechThreshold } from '../speech/vad'

export type VoiceState = 'idle' | 'requesting' | 'listening' | 'processing' | 'error'

// Voice-activity detection: RMS energy from an AnalyserNode. The noise floor is the MEDIAN of the first 400 ms (the old code used the MAX, so a farmer who started speaking at
// once raised the floor and was then "not heard"). Recording ends after 1.5 s of silence following detected speech. The server runs its own VAD + silence checks, so a
// recording the farmer ends MANUALLY is always sent: the browser must not discard audio the backend could have transcribed.
const SILENCE_MS = 1500, NO_SPEECH_MS = 9000, MAX_MS = 60000, MIN_SPEECH_MS = 300, MIN_SEND_MS = 500

/** Errors are CODES (messages.ts keys); VoiceStatus shows them in the farmer's language. Unknown text is shown as is. */
export function useVoice(onAudio: (blob: Blob) => Promise<void>) {
  const [state, setState] = useState<VoiceState>('idle')
  const [level, setLevel] = useState(0)
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const stopRef = useRef<((submit: boolean, reason?: string) => void) | null>(null)
  const cb = useRef(onAudio); cb.current = onAudio
  const busy = useRef(false)

  const start = useCallback(async () => {
    if (busy.current) return                                  // a recording or an upload is already in progress: no duplicate sessions
    busy.current = true; setError(null); setSeconds(0)
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') { busy.current = false; setError('noRecorder'); setState('error'); return }
    setState('requesting')
    let stream: MediaStream
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }) }
    catch (e: any) { busy.current = false; setError(e?.name === 'NotFoundError' ? 'noMic' : 'micBlocked'); setState('error'); return }

    const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find(m => MediaRecorder.isTypeSupported(m))
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
    const chunks: Blob[] = []
    rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
    const ctx = new AudioContext(); const an = ctx.createAnalyser(); an.fftSize = 1024
    ctx.createMediaStreamSource(stream).connect(an)
    const buf = new Float32Array(an.fftSize)
    const calib: number[] = []
    let floor = 0, spoke = false, speechMs = 0, lastVoice = 0, prev = 0, raf = 0, done = false, submit = false, reason: string | undefined
    const t0 = performance.now()
    const timer = window.setInterval(() => setSeconds(Math.floor((performance.now() - t0) / 1000)), 250)

    const finish = (doSubmit: boolean, why?: string) => {
      if (done) return; done = true; submit = doSubmit; reason = why
      cancelAnimationFrame(raf); if (rec.state !== 'inactive') rec.stop() }
    stopRef.current = finish

    rec.onstop = async () => {
      clearInterval(timer); stream.getTracks().forEach(t => t.stop()); ctx.close().catch(() => {}); setLevel(0); stopRef.current = null
      const lengthMs = performance.now() - t0
      if (!submit) { busy.current = false; if (reason) { setError(reason); setState('error') } else setState('idle'); return }
      if (!spoke && lengthMs < MIN_SEND_MS) { busy.current = false; setError('notHeard'); setState('error'); return }
      setState('processing')
      try { await cb.current(new Blob(chunks, { type: rec.mimeType })); setState('idle') }
      catch (e: any) { setError(e?.code ?? e?.message ?? 'generic'); setState('error') }
      finally { busy.current = false }
    }

    const tick = () => {
      an.getFloatTimeDomainData(buf)
      let s = 0; for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i]
      const rms = Math.sqrt(s / buf.length), now = performance.now() - t0, dt = now - prev; prev = now
      setLevel(Math.min(1, rms * 9))
      if (now < 400) { calib.push(rms); floor = median(calib) }
      else {
        if (rms > speechThreshold(floor)) { spoke = true; speechMs += dt; lastVoice = now }
        else if (spoke && speechMs >= MIN_SPEECH_MS && now - lastVoice > SILENCE_MS) { finish(true); return }
        else if (!spoke && now > NO_SPEECH_MS) { finish(false, 'notHeard'); return }
      }
      if (now > MAX_MS) { finish(true); return }
      raf = requestAnimationFrame(tick)
    }
    rec.start(); setState('listening'); raf = requestAnimationFrame(tick)
  }, [])

  /** The farmer taps the microphone again: end the recording and SEND it (the button says "tap to stop and send"). */
  const stop = useCallback(() => { stopRef.current?.(true) }, [])
  /** Discard the recording (Cancel button). */
  const cancel = useCallback(() => { stopRef.current?.(false); if (!stopRef.current) { busy.current = false } setState('idle') }, [])
  const reset = useCallback(() => { setError(null); setState('idle') }, [])
  useEffect(() => () => stopRef.current?.(false), [])
  return { state, level, seconds, error, start, stop, cancel, reset }
}

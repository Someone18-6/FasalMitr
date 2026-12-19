// Which engine REALLY produced the audio the farmer is hearing. Set from the X-TTS-Engine header of every /api/tts answer (and by the player for the
// device voice), shown under the conversation so a fallback voice is never mistaken for IndicF5.
export interface VoiceEngineInfo { engine: string; language: string; fallback?: string }
type Listener = (v: VoiceEngineInfo | null) => void
let current: VoiceEngineInfo | null = null
const listeners = new Set<Listener>()
export const voiceEngine = {
  get: () => current,
  set(v: VoiceEngineInfo | null) { current = v; listeners.forEach(l => l(v)) },
  subscribe(l: Listener) { listeners.add(l); return () => { listeners.delete(l) } },
}
/** Plain words for the status line. */
export function engineLabel(v: VoiceEngineInfo | null): string | null {
  if (!v) return null
  switch (v.engine) {
    case 'indicf5_local': case 'indicf5': return 'Voice: IndicF5'
    case 'mithi_fallback': return 'Fallback voice: Mithi (IndicF5 was not used' + (v.fallback ? ': ' + v.fallback : '') + ')'
    case 'mithi': return 'Voice: Mithi'
    case 'browser': return 'Device voice (no server voice for this language)'
    case 'static': return 'Voice: pre-recorded clip'
    default: return 'Voice: ' + v.engine
  }
}

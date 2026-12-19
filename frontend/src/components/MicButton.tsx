import Icon from './Icon'
import type { VoiceState } from '../hooks/useVoice'

export default function MicButton({ state, level, onStart, onStop, size = 'lg' }:
  { state: VoiceState; level: number; onStart: () => void; onStop: () => void; size?: 'lg' | 'sm' }) {
  const listening = state === 'listening', busy = state === 'processing' || state === 'requesting'
  const dim = size === 'lg' ? 'w-36 h-36 sm:w-44 sm:h-44' : 'w-14 h-14'
  const label = listening ? 'Listening. Tap to stop and send' : busy ? 'Please wait' : 'Tap to speak'
  return (
    <div className={`relative grid place-items-center ${size === 'lg' ? 'w-52 h-52 sm:w-64 sm:h-64' : 'w-14 h-14'}`}>
      {listening && <>
        <span className={`ring absolute rounded-full bg-leaf-500/40 ${dim}`} />
        <span className={`ring absolute rounded-full bg-leaf-500/30 ${dim}`} style={{ animationDelay: '.9s' }} />
      </>}
      <button type="button" onClick={listening ? onStop : onStart} disabled={busy} aria-label={label} aria-pressed={listening}
        style={{ transform: `scale(${1 + (listening ? level * 0.12 : 0)})` }}
        className={`relative ${dim} rounded-full grid place-items-center text-white shadow-soft transition-colors disabled:opacity-70
          ${listening ? 'bg-soil-500' : 'bg-leaf-600 hover:bg-leaf-700'} ${size === 'lg' ? 'ring-8 ring-leaf-100' : ''}`}>
        {busy ? <span className="w-8 h-8 rounded-full border-4 border-white/40 border-t-white animate-spin" />
          : <Icon n={listening ? 'stop' : 'mic'} className={size === 'lg' ? 'w-16 h-16' : 'w-7 h-7'} fill={listening} />}
      </button>
    </div>)
}

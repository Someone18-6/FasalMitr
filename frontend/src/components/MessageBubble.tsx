import { useState } from 'react'
import Icon from './Icon'
import VisualGuide from './VisualGuide'
import { languageLabel, type LanguageCode } from '../lang'
import { msg } from '../messages'
import type { Msg } from '../types'

const VISUAL_BTN: Record<LanguageCode, { plot: string; guide: string; hide: string }> = {
  en: { plot: 'Watch Farm Plot Plan', guide: 'Watch Visual Guide', hide: 'Hide Visual' },
  hi: { plot: 'खेत का नक्शा देखें', guide: 'दृश्य गाइड देखें', hide: 'दृश्य छिपाएँ' },
  te: { plot: 'పొలం ప్లాన్ చూడండి', guide: 'దృశ్య గైడ్ చూడండి', hide: 'దృశ్యం దాచు' },
  ta: { plot: 'பண்ணைத் திட்டம் பார்', guide: 'காட்சி வழிகாட்டி பார்', hide: 'காட்சியை மறை' },
  kn: { plot: 'ಹೊಲದ ಯೋಜನೆ ನೋಡಿ', guide: 'ದೃಶ್ಯ ಮಾರ್ಗದರ್ಶಿ ನೋಡಿ', hide: 'ದೃಶ್ಯ ಮರೆಮಾಡಿ' },
  ml: { plot: 'കൃഷിയിട പ്ലാൻ കാണുക', guide: 'ദൃശ്യ ഗൈഡ് കാണുക', hide: 'ദൃശ്യം മറയ്ക്കുക' },
  pa: { plot: 'ਖੇਤ ਦਾ ਨਕਸ਼ਾ ਦੇਖੋ', guide: 'ਦ੍ਰਿਸ਼ ਗਾਈਡ ਦੇਖੋ', hide: 'ਦ੍ਰਿਸ਼ ਲੁਕਾਓ' },
}

export default function MessageBubble({
  m,
  ui = 'en',
  speaking,
  busy,
  ttsOk,
  onSpeak,
  onStop,
  onFollowUp,
  visualSpeaking = false,
  visualBusy = false,
  onSpeakVisual,
}: {
  m: Msg
  ui?: LanguageCode
  speaking: boolean
  busy: boolean
  ttsOk: boolean
  onSpeak: () => void
  onStop: () => void
  onFollowUp: (q: string) => void
  visualSpeaking?: boolean
  visualBusy?: boolean
  onSpeakVisual?: (script: string) => void
}) {
  const [showVisual, setShowVisual] = useState(false)
  const lang = languageLabel(m.language)
  const replyLang = (m.responseLanguage ?? m.language ?? ui) as LanguageCode
  const vLabels = VISUAL_BTN[replyLang] ?? VISUAL_BTN[ui] ?? VISUAL_BTN.en

  if (m.role === 'user') return (
    <div className="flex justify-end"><div className="max-w-[85%] rounded-3xl rounded-br-md bg-leaf-600 text-white px-5 py-3 shadow-soft">
      <p className="whitespace-pre-wrap">{m.text}</p>
      <p className="mt-1 text-xs text-white/75 flex gap-2">{m.viaVoice && <span className="inline-flex items-center gap-1"><Icon n="mic" className="w-3 h-3" />Voice</span>}{lang}</p></div></div>)
  return (
    <div className="flex gap-3 items-start">
      <span className="shrink-0 w-10 h-10 rounded-full bg-leaf-100 text-leaf-700 grid place-items-center" aria-hidden><Icon n="leaf" /></span>
      <div className="max-w-[88%] rounded-3xl rounded-tl-md bg-white border border-leaf-100 shadow-soft px-5 py-4">
        {lang && <p className="text-xs font-semibold text-soil-700 mb-1 uppercase tracking-wide">{lang}</p>}
        <p className="whitespace-pre-wrap">{m.text}</p>
        {m.mode === 'fallback' && <p className="mt-2 text-sm text-soil-700" role="note">{msg(ui, 'fallbackBadge')}</p>}
        {!!m.sources?.length && <div className="mt-3 pt-3 border-t border-leaf-100 text-sm">
          <p className="font-semibold text-leaf-700">Sources</p>
          <ul className="list-disc pl-5 text-ink/80">{m.sources.map((s, i) => <li key={i}>{s.url ? <a className="underline text-leaf-700" href={s.url} target="_blank" rel="noreferrer">{s.label}</a> : s.label}</li>)}</ul></div>}

        <div className="mt-3 flex flex-wrap items-center gap-2">
          {ttsOk && (
            <button
              onClick={speaking || busy ? onStop : onSpeak}
              className="min-h-11 px-4 rounded-full bg-leaf-50 text-leaf-700 font-semibold inline-flex items-center gap-2 hover:bg-leaf-100"
              aria-label={speaking ? 'Stop speaking' : 'Listen to this answer'}
            >
              {busy ? <span className="w-4 h-4 rounded-full border-2 border-leaf-200 border-t-leaf-600 animate-spin" /> : <Icon n={speaking ? 'stop' : 'vol'} className="w-5 h-5" />}
              {speaking ? 'Stop' : busy ? 'Loading voice…' : 'Listen'}
            </button>
          )}

          {m.visual && (
            <button
              type="button"
              onClick={() => {
                if (showVisual && (visualSpeaking || visualBusy)) onStop()
                setShowVisual(v => !v)
              }}
              className="min-h-11 px-4 rounded-full border border-leaf-200 bg-paper text-leaf-700 font-semibold inline-flex items-center gap-2 hover:bg-leaf-50"
            >
              <span>{m.visual.mode === 'plot_plan' ? '🗺️' : '🎬'}</span>
              {showVisual
                ? vLabels.hide
                : m.visual.mode === 'plot_plan'
                ? vLabels.plot
                : vLabels.guide}
            </button>
          )}
        </div>

        {m.visual && showVisual && (
          <VisualGuide
            visual={m.visual}
            language={replyLang in VISUAL_BTN ? replyLang : ui}
            speaking={visualSpeaking}
            busy={visualBusy}
            onNarrate={script => onSpeakVisual?.(script)}
            onStop={onStop}
          />
        )}

        {!!m.followUps?.length && <div className="mt-3 flex flex-wrap gap-2">{m.followUps.map(q =>
          <button key={q} onClick={() => onFollowUp(q)} className="min-h-11 px-4 py-1 rounded-full border border-leaf-200 text-left hover:bg-leaf-50">{q}</button>)}</div>}
      </div></div>)
}
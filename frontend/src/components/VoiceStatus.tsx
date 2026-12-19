import type { Review } from '../types'
import Icon from './Icon'
import type { VoiceState } from '../hooks/useVoice'
import { LANGUAGES, copyFor, type LanguageCode } from '../lang'
import { msg } from '../messages'

const mmss = (s: number) =>
  `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`

export type { Review } from '../types'

const VOICE_TEXT: Record<
  LanguageCode,
  {
    checkHeard: string
    unsureHeard: string
    correctText: string
    heardText: string
    yesAsk: string
    recordAgain: string
    listening: string
    speakNaturally: string
    answerWhenStop: string
    cancel: string
    waitingPermission: string
    understandingVoice: string
  }
> = {
  en: {
    checkHeard: 'Check what I heard',
    unsureHeard: 'I am not fully sure I heard you correctly.',
    correctText: 'Please correct the text if needed.',
    heardText: 'Heard text',
    yesAsk: 'Yes, ask this',
    recordAgain: 'Record again',
    listening: 'Listening…',
    speakNaturally: 'speak naturally',
    answerWhenStop: 'I will answer when you stop speaking',
    cancel: 'Cancel',
    waitingPermission: 'Waiting for microphone permission… please tap “Allow”.',
    understandingVoice: 'Understanding your voice…',
  },
  hi: {
    checkHeard: 'मैंने क्या सुना, जाँचें',
    unsureHeard: 'मुझे पूरी तरह यकीन नहीं है कि मैंने आपको सही सुना।',
    correctText: 'ज़रूरत हो तो लिखे हुए शब्द ठीक करें।',
    heardText: 'सुने गए शब्द',
    yesAsk: 'हाँ, यही पूछें',
    recordAgain: 'फिर से रिकॉर्ड करें',
    listening: 'सुन रहा हूँ…',
    speakNaturally: 'स्वाभाविक रूप से बोलें',
    answerWhenStop: 'आपके बोलना बंद करने पर मैं जवाब दूँगा',
    cancel: 'रद्द करें',
    waitingPermission: 'माइक्रोफ़ोन की अनुमति का इंतज़ार है… कृपया “Allow” दबाएँ।',
    understandingVoice: 'आपकी आवाज़ समझ रहा हूँ…',
  },
  te: {
    checkHeard: 'నేను విన్నదాన్ని తనిఖీ చేయండి',
    unsureHeard: 'మీ మాటలను సరిగ్గా విన్నానో లేదో నాకు పూర్తిగా తెలియదు.',
    correctText: 'అవసరమైతే విన్న వచనాన్ని సరిచేయండి.',
    heardText: 'విన్న మాటలు',
    yesAsk: 'అవును, ఇదే అడగండి',
    recordAgain: 'మళ్లీ రికార్డ్ చేయండి',
    listening: 'వింటున్నాను…',
    speakNaturally: 'సహజంగా మాట్లాడండి',
    answerWhenStop: 'మీరు మాట్లాడటం ఆపినప్పుడు సమాధానం ఇస్తాను',
    cancel: 'రద్దు చేయండి',
    waitingPermission: 'మైక్రోఫోన్ అనుమతి కోసం వేచి ఉంది… దయచేసి “Allow” నొక్కండి.',
    understandingVoice: 'మీ మాటలను అర్థం చేసుకుంటున్నాను…',
  },
  ta: {
    checkHeard: 'நான் கேட்டதைச் சரிபார்க்கவும்',
    unsureHeard: 'நீங்கள் சொன்னதைச் சரியாகக் கேட்டேனா என்று உறுதியாகத் தெரியவில்லை.',
    correctText: 'தேவைப்பட்டால் கேட்ட உரையைத் திருத்தவும்.',
    heardText: 'கேட்ட சொற்கள்',
    yesAsk: 'ஆம், இதைக் கேள்',
    recordAgain: 'மீண்டும் பதிவு செய்',
    listening: 'கேட்டுக்கொண்டிருக்கிறேன்…',
    speakNaturally: 'இயல்பாகப் பேசுங்கள்',
    answerWhenStop: 'நீங்கள் பேசுவதை நிறுத்தியதும் பதிலளிக்கிறேன்',
    cancel: 'ரத்துசெய்',
    waitingPermission: 'மைக்ரோஃபோன் அனுமதிக்காகக் காத்திருக்கிறது… “Allow” என்பதைத் தட்டவும்.',
    understandingVoice: 'உங்கள் குரலைப் புரிந்துகொள்கிறேன்…',
  },
  kn: {
    checkHeard: 'ನಾನು ಕೇಳಿದ್ದನ್ನು ಪರಿಶೀಲಿಸಿ',
    unsureHeard: 'ನಿಮ್ಮ ಮಾತನ್ನು ಸರಿಯಾಗಿ ಕೇಳಿದ್ದೇನೆಯೇ ಎಂದು ನನಗೆ ಖಚಿತವಿಲ್ಲ.',
    correctText: 'ಅಗತ್ಯವಿದ್ದರೆ ಕೇಳಿದ ಪಠ್ಯವನ್ನು ತಿದ್ದಿ.',
    heardText: 'ಕೇಳಿದ ಮಾತು',
    yesAsk: 'ಹೌದು, ಇದನ್ನೇ ಕೇಳಿ',
    recordAgain: 'ಮತ್ತೆ ರೆಕಾರ್ಡ್ ಮಾಡಿ',
    listening: 'ಕೇಳುತ್ತಿದ್ದೇನೆ…',
    speakNaturally: 'ಸಹಜವಾಗಿ ಮಾತನಾಡಿ',
    answerWhenStop: 'ನೀವು ಮಾತನಾಡುವುದನ್ನು ನಿಲ್ಲಿಸಿದಾಗ ಉತ್ತರಿಸುತ್ತೇನೆ',
    cancel: 'ರದ್ದುಮಾಡಿ',
    waitingPermission: 'ಮೈಕ್ರೊಫೋನ್ ಅನುಮತಿಗಾಗಿ ಕಾಯುತ್ತಿದೆ… ದಯವಿಟ್ಟು “Allow” ಒತ್ತಿ.',
    understandingVoice: 'ನಿಮ್ಮ ಮಾತನ್ನು ಅರ್ಥಮಾಡಿಕೊಳ್ಳುತ್ತಿದ್ದೇನೆ…',
  },
  ml: {
    checkHeard: 'കേട്ടത് പരിശോധിക്കുക',
    unsureHeard: 'നിങ്ങൾ പറഞ്ഞത് ശരിയായി കേട്ടോ എന്ന് ഉറപ്പില്ല.',
    correctText: 'ആവശ്യമെങ്കിൽ കേട്ട വാക്കുകൾ തിരുത്തുക.',
    heardText: 'കേട്ട വാക്കുകൾ',
    yesAsk: 'അതെ, ഇത് ചോദിക്കൂ',
    recordAgain: 'വീണ്ടും റെക്കോർഡ് ചെയ്യൂ',
    listening: 'കേൾക്കുന്നു…',
    speakNaturally: 'സ്വാഭാവികമായി സംസാരിക്കൂ',
    answerWhenStop: 'നിങ്ങൾ സംസാരിച്ചു കഴിഞ്ഞാൽ ഞാൻ മറുപടി നൽകാം',
    cancel: 'റദ്ദാക്കുക',
    waitingPermission: 'മൈക്രോഫോൺ അനുമതിക്കായി കാത്തിരിക്കുന്നു… “Allow” അമർത്തുക.',
    understandingVoice: 'നിങ്ങളുടെ ശബ്ദം മനസ്സിലാക്കുന്നു…',
  },
  pa: {
    checkHeard: 'ਮੈਂ ਕੀ ਸੁਣਿਆ, ਜਾਂਚੋ',
    unsureHeard: 'ਮੈਨੂੰ ਪੂਰਾ ਯਕੀਨ ਨਹੀਂ ਹੈ ਕਿ ਮੈਂ ਤੁਹਾਨੂੰ ਸਹੀ ਸੁਣਿਆ।',
    correctText: 'ਜੇ ਲੋੜ ਹੋਵੇ ਤਾਂ ਲਿਖੇ ਹੋਏ ਸ਼ਬਦ ਠੀਕ ਕਰੋ।',
    heardText: 'ਸੁਣੇ ਗਏ ਸ਼ਬਦ',
    yesAsk: 'ਹਾਂ, ਇਹੀ ਪੁੱਛੋ',
    recordAgain: 'ਦੁਬਾਰਾ ਰਿਕਾਰਡ ਕਰੋ',
    listening: 'ਸੁਣ ਰਿਹਾ ਹਾਂ…',
    speakNaturally: 'ਕੁਦਰਤੀ ਢੰਗ ਨਾਲ ਬੋਲੋ',
    answerWhenStop: 'ਤੁਹਾਡੇ ਬੋਲਣਾ ਬੰਦ ਕਰਨ ਤੇ ਮੈਂ ਜਵਾਬ ਦੇਵਾਂਗਾ',
    cancel: 'ਰੱਦ ਕਰੋ',
    waitingPermission: 'ਮਾਈਕ੍ਰੋਫ਼ੋਨ ਦੀ ਇਜਾਜ਼ਤ ਦੀ ਉਡੀਕ ਹੈ… ਕਿਰਪਾ ਕਰਕੇ “Allow” ਦਬਾਓ।',
    understandingVoice: 'ਤੁਹਾਡੀ ਆਵਾਜ਼ ਸਮਝ ਰਿਹਾ ਹਾਂ…',
  },
}

const nativeName = (c: string) => LANGUAGES.find(l => l.code === c)?.native ?? c

export default function VoiceStatus(p: {
  language: LanguageCode
  state: VoiceState
  seconds: number
  error: string | null
  review: Review | null
  onCancel: () => void
  onRetry: () => void
  onReviewChange: (t: string) => void
  onConfirm: () => void
  onDiscard: () => void
}) {
  const text = VOICE_TEXT[p.language]
  const tryAgain = copyFor(p.language).tryAgain
  const box =
    'mx-auto w-full max-w-xl rounded-2xl bg-white shadow-soft border border-leaf-100 p-4 text-center'

  if (p.review) {
    return (
      <div className={box} role="group" aria-label={text.checkHeard}>
        <p className="font-semibold mb-1">{text.unsureHeard}</p>
        <p className="text-sm text-ink/70 mb-2">{text.correctText}</p>
        {p.review.languageMismatch && (
          <p className="text-sm text-soil-700 mb-2" role="note">
            Language selected: {nativeName(p.review.selectedLanguage)}. It also sounded like {nativeName(p.review.languageMismatch)}. Your selection is kept.
          </p>
        )}
        <textarea
          value={p.review.text}
          onChange={e => p.onReviewChange(e.target.value)}
          rows={3}
          aria-label={text.heardText}
          className="w-full rounded-xl border border-leaf-200 p-3 text-lg bg-paper"
        />
        <div className="mt-3 flex gap-3 justify-center flex-wrap">
          <button
            onClick={p.onConfirm}
            disabled={!p.review.text.trim()}
            className="min-h-12 px-5 rounded-full bg-leaf-600 text-white font-semibold disabled:opacity-50"
          >
            {text.yesAsk}
          </button>
          <button
            onClick={p.onDiscard}
            className="min-h-12 px-5 rounded-full border border-leaf-200 font-semibold"
          >
            {text.recordAgain}
          </button>
        </div>
      </div>
    )
  }

  if (p.state === 'listening') {
    return (
      <div className={box} role="status" aria-live="polite">
        <p className="text-lg font-semibold text-soil-700">
          {text.listening} {text.speakNaturally}
        </p>
        <p className="text-sm text-ink/70">
          <span className="tabular-nums">{mmss(p.seconds)}</span> ·{' '}
          {text.answerWhenStop}
        </p>
        <button
          onClick={p.onCancel}
          className="mt-2 min-h-11 px-4 rounded-full border border-leaf-200 inline-flex items-center gap-2"
        >
          <Icon n="x" className="w-4 h-4" />
          {text.cancel}
        </button>
      </div>
    )
  }

  if (p.state === 'requesting') {
    return (
      <div className={box} role="status">
        {text.waitingPermission}
      </div>
    )
  }

  if (p.state === 'processing') {
    return (
      <div className={box} role="status" aria-live="polite">
        <span className="inline-flex gap-1 align-middle mr-2">
          {[0, 1, 2].map(i => (
            <i
              key={i}
              className="dot w-2.5 h-2.5 rounded-full bg-leaf-600 inline-block"
              style={{ animationDelay: `${i * 0.2}s` }}
            />
          ))}
        </span>
        {text.understandingVoice}
      </div>
    )
  }

  if (p.state === 'error' && p.error) {
    return (
      <div className={`${box} border-red-200`} role="alert">
        <p className="text-red-800">{msg(p.language, p.error, p.error)}</p>
        <button
          onClick={p.onRetry}
          className="mt-2 min-h-11 px-4 rounded-full bg-leaf-600 text-white inline-flex items-center gap-2"
        >
          <Icon n="retry" className="w-4 h-4" />
          {tryAgain}
        </button>
      </div>
    )
  }

  return null
}
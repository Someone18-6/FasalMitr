import { useEffect, useState } from 'react'
import { api } from './api'
import Icon from './components/Icon'
import About from './pages/About'
import ExpertReview from './pages/ExpertReview'
import History from './pages/History'
import Home from './pages/Home'
import HotspotMap from './pages/HotspotMap'
import LeafScreen from './pages/LeafScreen'
import { useChat } from './hooks/useChat'
import { useSpeaker } from './hooks/useSpeaker'
import { copyFor, LANGUAGES, type LanguageCode } from './lang'
import type { Page } from './types'

const PS02_NAV: Record<LanguageCode, { screen: string; hotspots: string; review: string }> = {
  en: { screen: 'Screen', hotspots: 'Hotspots', review: 'Review' },
  hi: { screen: 'जाँच', hotspots: 'हॉटस्पॉट', review: 'समीक्षा' },
  te: { screen: 'తనిఖీ', hotspots: 'హాట్‌స్పాట్‌లు', review: 'సమీక్ష' },
  ta: { screen: 'பரிசோதனை', hotspots: 'ஹாட்ஸ்பாட்', review: 'மதிப்பாய்வு' },
  kn: { screen: 'ಪರೀಕ್ಷೆ', hotspots: 'ಹಾಟ್‌ಸ್ಪಾಟ್', review: 'ವಿಮರ್ಶೆ' },
  ml: { screen: 'പരിശോധന', hotspots: 'ഹോട്ട്‌സ്പോട്ട്', review: 'അവലോകനം' },
}

const NAV: { id: Page; label: (copy: ReturnType<typeof copyFor>, lang: LanguageCode) => string; icon: string }[] = [
  { id: 'home', label: c => c.home, icon: 'home' },
  { id: 'screen', label: (_c, lang) => PS02_NAV[lang].screen, icon: 'leaf' },
  { id: 'hotspots', label: (_c, lang) => PS02_NAV[lang].hotspots, icon: 'leaf' },
  { id: 'review', label: (_c, lang) => PS02_NAV[lang].review, icon: 'info' },
  { id: 'history', label: c => c.history, icon: 'clock' },
  { id: 'about', label: c => c.about, icon: 'info' },
]

export default function App() {
  const [page, setPage] = useState<Page>('home')
  const [autoSpeak, setAutoSpeak] = useState(true)
  const [online, setOnline] = useState<boolean | null>(null)

  const [language, setLanguage] = useState<LanguageCode | null>(() => {
    const saved = localStorage.getItem('annadaatha-language')
    return LANGUAGES.some(l => l.code === saved)
      ? (saved as LanguageCode)
      : null
  })

  const chat = useChat()
  const speaker = useSpeaker()

  useEffect(() => {
    api.health().then(setOnline)
  }, [])

  useEffect(() => {
    if (language) {
      localStorage.setItem('annadaatha-language', language)
    }
  }, [language])

  if (!language) {
    return (
      <main className="min-h-dvh bg-paper text-ink grid place-items-center px-5">
        <section className="w-full max-w-lg text-center">
          <h1 className="font-display text-3xl font-bold text-leaf-900">
            Choose your language / अपनी भाषा चुनें
          </h1>

          <p className="mt-2 text-ink/70">
            మీ భాషను ఎంచుకోండి · உங்கள் மொழியைத் தேர்ந்தெடுக்கவும் ·
            ನಿಮ್ಮ ಭಾಷೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ · നിങ്ങളുടെ ഭാഷ തിരഞ്ഞെടുക്കുക
          </p>

          <div className="mt-6 grid grid-cols-2 sm:grid-cols-3 gap-3">
            {LANGUAGES.map(l => (
              <button
                key={l.code}
                onClick={() => setLanguage(l.code)}
                className="min-h-14 rounded-2xl bg-white border border-leaf-200 px-4 font-semibold shadow-sm hover:border-leaf-600"
              >
                {l.native}
              </button>
            ))}
          </div>
        </section>
      </main>
    )
  }

  const copy = copyFor(language)

  const btn = (n: typeof NAV[number], cls: string) => (
    <button
      key={n.id}
      onClick={() => setPage(n.id)}
      aria-current={page === n.id ? 'page' : undefined}
      className={
        cls +
        (page === n.id
          ? ' bg-leaf-100 text-leaf-700 font-semibold'
          : ' text-ink/70')
      }
    >
      <Icon n={n.icon} className="w-6 h-6" />
      <span>{n.label(copy, language)}</span>
    </button>
  )

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-20 bg-paper/90 backdrop-blur border-b border-leaf-100">
        <div className="max-w-5xl mx-auto px-4 h-16 flex items-center justify-between gap-3">
          <button
            onClick={() => setPage('home')}
            className="flex items-center gap-2 font-display text-xl font-bold text-leaf-700"
          >
            <span className="w-9 h-9 rounded-xl bg-leaf-600 text-white grid place-items-center">
              <Icon n="leaf" />
            </span>
            FasalMitr
          </button>

          <div className="flex items-center gap-3">
            {online === false && (
              <span className="hidden sm:inline text-sm text-red-800" role="status">
                {copy.serverNotReachable}
              </span>
            )}

            <select
              aria-label="Choose language"
              value={language}
              onChange={e => setLanguage(e.target.value as LanguageCode)}
              className="min-h-10 rounded-full border border-leaf-200 bg-white px-3"
            >
              {LANGUAGES.map(l => (
                <option key={l.code} value={l.code}>
                  {l.native}
                </option>
              ))}
            </select>

            <nav className="hidden md:flex gap-1" aria-label="Main">
              {NAV.map(n =>
                btn(n, 'min-h-11 px-4 rounded-full inline-flex items-center gap-2')
              )}
            </nav>
          </div>
        </div>
      </header>

      <main className="pb-20 md:pb-6">
        {page === 'home' && (
          <Home
            language={language}
            onLanguageChange={setLanguage}
            chat={chat}
            speaker={speaker}
            autoSpeak={autoSpeak}
            setAutoSpeak={setAutoSpeak}
          />
        )}

        {page === 'screen' && <LeafScreen language={language} />}

        {page === 'hotspots' && <HotspotMap language={language} />}

        {page === 'review' && <ExpertReview language={language} />}

        {page === 'history' && (
          <History
            language={language}
            onOpen={(id, msgs) => {
              speaker.stop()
              chat.load(id, msgs)
              setPage('home')
            }}
          />
        )}

        {page === 'about' && <About language={language} />}
      </main>

      <nav
        className="md:hidden fixed bottom-0 inset-x-0 z-20 bg-white border-t border-leaf-100 grid grid-cols-6 px-2 py-1"
        aria-label="Main"
      >
        {NAV.map(n =>
          btn(n, 'min-h-14 rounded-2xl flex flex-col items-center justify-center text-[11px] gap-0.5')
        )}
      </nav>
    </div>
  )
}
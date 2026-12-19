import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import Icon from '../components/Icon'
import MicButton from '../components/MicButton'
import MessageBubble from '../components/MessageBubble'
import VoiceStatus from '../components/VoiceStatus'
import { copyFor, examplesFor, LANGUAGES, type LanguageCode } from '../lang'
import { engineLabel, voiceEngine, type VoiceEngineInfo } from '../speech/engineInfo'
import { CodedError, msg, REASON_KEY, SIGNATURE, speakable, staticClip, WELCOME, YES_NO } from '../messages'
import { useVoice } from '../hooks/useVoice'
import type { useChat } from '../hooks/useChat'
import type { useSpeaker } from '../hooks/useSpeaker'
import type { Review } from '../types'

interface Props {
  language: LanguageCode
  onLanguageChange?: (lang: LanguageCode) => void
  chat: ReturnType<typeof useChat>
  speaker: ReturnType<typeof useSpeaker>
  autoSpeak: boolean
  setAutoSpeak: (v: boolean) => void
}

export default function Home({
  language,
  onLanguageChange,
  chat,
  speaker,
  autoSpeak,
  setAutoSpeak,
}: Props) {
  const [text, setText] = useState('')
  const [review, setReview] = useState<Review | null>(null)
  const end = useRef<HTMLDivElement>(null)

  const copy = copyFor(language)
  const examples = examplesFor(language)
  const started = chat.messages.length > 0

  const recLang = useRef<LanguageCode>(language)
  const askSeq = useRef(0)
  const autoSpeakRef = useRef(autoSpeak)
  autoSpeakRef.current = autoSpeak
  const [voiceInfo, setVoiceInfo] = useState<VoiceEngineInfo | null>(voiceEngine.get())
  useEffect(() => voiceEngine.subscribe(setVoiceInfo), [])
  const closingOpen = useRef(false)

  const ask = async (t: string, viaVoice = false, opts?: { language?: LanguageCode; detectedLanguage?: string | null }) => {
    if (chat.loading) return
    const lang = opts?.language ?? language
    const seq = ++askSeq.current
    speaker.stop()
    const m = await chat.send(t, lang, viaVoice, opts?.detectedLanguage ?? undefined)
    if (!m || seq !== askSeq.current) return
    if (autoSpeakRef.current) void speaker.speak(m.id, m.text, m.responseLanguage ?? m.language ?? lang, m.speechChunks)
  }

  const voice = useVoice(async blob => {
    const spoken = recLang.current
    const r = closingOpen.current ? await api.transcribe(blob, spoken, 'yes_no') : await api.transcribe(blob, spoken)
    if (!r.text) throw new CodedError(REASON_KEY[r.reason ?? ''] ?? 'notHeard')
    if (r.uncertain || r.languageMismatch) {
      setReview({ text: r.text, selectedLanguage: spoken, detectedLanguage: r.detectedLanguage, transcriptConfidence: r.transcriptConfidence, languageMismatch: r.languageMismatch })
      return
    }
    await ask(r.text, true, { language: spoken, detectedLanguage: r.detectedLanguage })
  })

  const welcomeId = `welcome:${language}`
  useEffect(() => {
    if (started || !autoSpeakRef.current) return
    void speaker.speak(welcomeId, speakable(WELCOME[language]), language, undefined, staticClip('welcome', language))
    return () => speaker.stop()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [language, started])

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [chat.messages.length, chat.loading])

  const submitTyped = (e: React.FormEvent) => {
    e.preventDefault()
    const t = text.trim()
    if (!t || chat.loading) return
    setText('')
    ask(t)
  }

  const startVoice = () => {
    speaker.stop()
    recLang.current = language
    voice.start()
  }

  const busy = chat.loading || voice.state === 'processing'

  const last = chat.messages[chat.messages.length - 1]
  const closing = last?.role === 'assistant' ? last.closing : undefined
  const closingLang = (last?.responseLanguage ?? last?.language ?? language) as LanguageCode
  const yesNo = last?.closingWords ?? YES_NO[closingLang] ?? YES_NO.en
  closingOpen.current = closing === 'ask' || closing === 'clarify'

  const toggle = (
    <label className="inline-flex items-center gap-2 min-h-11 cursor-pointer">
      <input type="checkbox" checked={autoSpeak} onChange={e => setAutoSpeak(e.target.checked)} className="w-5 h-5 accent-leaf-600" />
      {copy.speakAnswers}
    </label>
  )

  const status = (
    <VoiceStatus
      language={language}
      state={voice.state}
      seconds={voice.seconds}
      error={voice.error}
      review={review}
      onCancel={voice.cancel}
      onRetry={startVoice}
      onReviewChange={t => setReview(r => (r ? { ...r, text: t } : r))}
      onConfirm={() => {
        const r = review
        setReview(null)
        if (r) ask(r.text, true, { language: r.selectedLanguage as LanguageCode, detectedLanguage: r.detectedLanguage })
      }}
      onDiscard={() => {
        setReview(null)
        startVoice()
      }}
    />
  )

  const typed = (
    <form
      onSubmit={submitTyped}
      className="flex gap-2 w-full max-w-xl mx-auto items-center"
    >
      {started && (
        <MicButton
          size="sm"
          state={voice.state}
          level={voice.level}
          onStart={startVoice}
          onStop={voice.stop}
        />
      )}

      <label className="sr-only" htmlFor="q">
        {copy.inputPlaceholder}
      </label>

      <input
        id="q"
        value={text}
        onChange={e => setText(e.target.value)}
        placeholder={copy.inputPlaceholder}
        autoComplete="off"
        className="flex-1 min-w-0 min-h-14 rounded-full border border-leaf-200 bg-white px-5 text-lg shadow-soft"
      />

      <button
        type="submit"
        disabled={!text.trim() || busy}
        aria-label={copy.send}
        className="min-h-14 w-14 rounded-full bg-leaf-600 text-white grid place-items-center disabled:opacity-40"
      >
        <Icon n="send" />
      </button>
    </form>
  )

  if (!started) {
    return (
      <section className="px-4 pt-6 pb-28 md:pb-12 text-center">
        <p className="inline-block rounded-full bg-leaf-100 text-leaf-700 font-semibold px-4 py-1 text-sm">
          {copy.voiceHelp}
        </p>

        <h1 className="font-display text-4xl sm:text-5xl font-bold text-leaf-900 mt-4">
          {copy.title}
        </h1>

        <div className="mt-4 max-w-xl mx-auto rounded-2xl bg-white border border-leaf-100 shadow-soft px-5 py-4" role="region" aria-label="Welcome">
          <p className="text-xl font-semibold text-leaf-900" lang={language}>{WELCOME[language]}</p>
          <p className="mt-2 text-sm text-ink/70">{copy.greeting}</p>
          <div className="mt-3 flex items-center justify-center gap-4 flex-wrap">
            <button
              type="button"
              onClick={() => (speaker.playingId === welcomeId || speaker.busyId === welcomeId ? speaker.stop() : void speaker.speak(welcomeId, speakable(WELCOME[language]), language, undefined, staticClip('welcome', language)))}
              className="min-h-11 px-4 rounded-full bg-leaf-50 text-leaf-700 font-semibold inline-flex items-center gap-2 hover:bg-leaf-100"
            >
              {speaker.busyId === welcomeId ? <span className="w-4 h-4 rounded-full border-2 border-leaf-200 border-t-leaf-600 animate-spin" /> : <Icon n={speaker.playingId === welcomeId ? 'stop' : 'vol'} className="w-5 h-5" />}
              {speaker.playingId === welcomeId ? 'Stop' : msg(language, 'hearGreeting')}
            </button>
            {toggle}
          </div>
          {speaker.blocked && <p className="mt-2 text-sm text-soil-700" role="status">{msg(language, 'greetingBlocked')}</p>}
          {speaker.notice && !speaker.blocked && <p className="mt-2 text-sm text-soil-700" role="status">{speaker.notice}</p>}
          {speaker.error && <p className="mt-2 text-sm text-red-800" role="alert">{speaker.error}</p>}
        </div>

        <div className="mt-6 flex justify-center">
          <MicButton
            state={voice.state}
            level={voice.level}
            onStart={startVoice}
            onStop={voice.stop}
          />
        </div>

        {voice.state === 'idle' && !review && (
          <p className="font-semibold text-leaf-700 -mt-2 mb-3">
            {copy.tapToSpeak}
          </p>
        )}

        <div className="mb-4">{status}</div>

        <div
          className="flex flex-wrap justify-center gap-2 my-5"
          aria-label="Supported languages"
        >
          {LANGUAGES.map(l => {
            const active = l.code === language
            return (
              <button
                key={l.code}
                type="button"
                onClick={() => {
                  speaker.stop()
                  setReview(null)
                  onLanguageChange?.(l.code)
                }}
                aria-pressed={active}
                title={l.name}
                className={`min-h-11 rounded-full px-4 py-1.5 font-semibold border shadow-sm cursor-pointer ${
                  active
                    ? 'bg-leaf-600 text-white border-leaf-600'
                    : 'bg-white text-ink border-leaf-100 hover:border-leaf-500'
                }`}
              >
                {l.native}
              </button>
            )
          })}
        </div>

        <div className="mb-6">{typed}</div>

        <p className="text-sm font-semibold text-soil-700 mb-2">
          {copy.tryAsking}
        </p>

        <div className="grid sm:grid-cols-2 gap-3 max-w-2xl mx-auto">
          {examples.map(q => (
            <button
              key={q}
              onClick={() => ask(q)}
              disabled={busy}
              className="min-h-14 rounded-2xl bg-white border border-leaf-100 px-4 py-3 text-left shadow-sm hover:border-leaf-500 disabled:opacity-60"
            >
              {q}
            </button>
          ))}
        </div>
      </section>
    )
  }

  return (
    <section className="flex flex-col min-h-[calc(100dvh-4.5rem)] md:min-h-[calc(100dvh-4rem)]">
      <div className="max-w-3xl w-full mx-auto px-4 pt-4 flex items-center justify-between gap-2 flex-wrap">
        <button
          onClick={() => {
            speaker.stop()
            chat.reset()
          }}
          className="min-h-11 px-4 rounded-full border border-leaf-200 bg-white inline-flex items-center gap-2 font-semibold"
        >
          <Icon n="plus" className="w-5 h-5" />
          {copy.newConversation}
        </button>

        {toggle}
      </div>

      <div
        className="flex-1 max-w-3xl w-full mx-auto px-4 py-4 space-y-5"
        aria-live="polite"
      >
        {chat.messages.map(m => (
          <MessageBubble
            key={m.id}
            m={m}
            ui={language}
            ttsOk
            speaking={speaker.playingId === m.id}
            busy={speaker.busyId === m.id}
            onSpeak={() => speaker.speak(m.id, m.text, m.responseLanguage ?? m.language ?? language, m.speechChunks)}
            onStop={speaker.stop}
            onFollowUp={q => ask(q)}
            visualSpeaking={speaker.playingId === `visual:${m.id}`}
            visualBusy={speaker.busyId === `visual:${m.id}`}
            onSpeakVisual={script => speaker.speak(`visual:${m.id}`, script, m.responseLanguage ?? m.language ?? language)}
          />
        ))}

        {(closing === 'ask' || closing === 'clarify') && !busy && (
          <div className="flex gap-3 ml-[3.25rem]" role="group" aria-label="Was your question answered?">
            <button type="button" onClick={() => ask(yesNo.yes, false, { language: closingLang })} className="min-h-12 min-w-24 px-6 rounded-full bg-leaf-600 text-white text-lg font-semibold">{yesNo.yes}</button>
            <button type="button" onClick={() => ask(yesNo.no, false, { language: closingLang })} className="min-h-12 min-w-24 px-6 rounded-full border border-leaf-200 bg-white text-lg font-semibold">{yesNo.no}</button>
          </div>
        )}

        {closing === 'closed' && (
          <p className="text-center font-display text-3xl font-bold text-leaf-900 py-4" lang={closingLang} role="status">{last?.signature ?? SIGNATURE[closingLang]}</p>
        )}

        {chat.loading && (
          <div
            className="flex gap-2 items-center text-leaf-700 font-medium"
            role="status"
          >
            {[0, 1, 2].map(i => (
              <i
                key={i}
                className="dot w-2.5 h-2.5 rounded-full bg-leaf-600"
                style={{ animationDelay: `${i * 0.2}s` }}
              />
            ))}
            {copy.thinking}
          </div>
        )}

        {chat.error && (
          <div
            role="alert"
            className="rounded-2xl bg-red-50 border border-red-200 p-4"
          >
            <p className="text-red-800">{chat.error.code ? msg(language, chat.error.code, chat.error.text) : chat.error.text}</p>
            <button
              onClick={() => ask(chat.error!.retry)}
              className="mt-2 min-h-11 px-4 rounded-full bg-leaf-600 text-white inline-flex items-center gap-2"
            >
              <Icon n="retry" className="w-4 h-4" />
              {copy.tryAgain}
            </button>
          </div>
        )}

        {engineLabel(voiceInfo) && (
          <p className="text-center text-xs text-soil-700" role="status" data-testid="voice-engine">
            {engineLabel(voiceInfo)} · {LANGUAGES.find(l => l.code === voiceInfo!.language)?.name ?? voiceInfo!.language}
          </p>
        )}

        {speaker.notice && !speaker.error && (
          <p className="text-sm text-soil-700" role="status">
            {speaker.notice}
          </p>
        )}

        {speaker.error && (
          <p className="text-sm text-red-800" role="alert">
            {speaker.error}
          </p>
        )}

        <div ref={end} />
      </div>

      <div className="sticky bottom-16 md:bottom-0 bg-paper/95 backdrop-blur border-t border-leaf-100 px-4 py-3 space-y-3">
        {status}
        {typed}
      </div>
    </section>
  )
}
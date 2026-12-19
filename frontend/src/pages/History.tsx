import { useEffect, useState } from 'react'
import { api } from '../api'
import Icon from '../components/Icon'
import { copyFor, type LanguageCode } from '../lang'
import type { ConversationSummary } from '../types'

const LOCALES: Record<LanguageCode, string> = {
  en: 'en-IN',
  hi: 'hi-IN',
  te: 'te-IN',
  ta: 'ta-IN',
  kn: 'kn-IN',
  ml: 'ml-IN',
  pa: 'pa-IN',
}

const fmt = (when: string | undefined, language: LanguageCode) => {
  if (!when) return ''
  const date = new Date(when)
  return isNaN(+date)
    ? when
    : date.toLocaleString(LOCALES[language], {
        dateStyle: 'medium',
        timeStyle: 'short',
      })
}

export default function History({
  language,
  onOpen,
}: {
  language: LanguageCode
  onOpen: (
    id: string,
    msgs: Awaited<ReturnType<typeof api.conversation>>
  ) => void
}) {
  const [items, setItems] = useState<ConversationSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [confirm, setConfirm] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const copy = copyFor(language)

  const load = () => {
    setError(null)
    setItems(null)
    api.conversations().then(setItems).catch(e => setError(e.message))
  }

  useEffect(load, [])

  const open = async (id: string) => {
    setBusy(id)
    try {
      onOpen(id, await api.conversation(id))
    } catch (e: any) {
      setError(e.message)
      setBusy(null)
    }
  }

  const del = async (id: string) => {
    setBusy(id)
    try {
      await api.remove(id)
      setItems(l => l?.filter(c => c.id !== id) ?? null)
      setConfirm(null)
    } catch (e: any) {
      setError(e.message)
    }
    setBusy(null)
  }

  return (
    <section className="max-w-3xl mx-auto px-4 py-6 pb-28">
      <h1 className="font-display text-3xl font-bold text-leaf-900">
        {copy.historyTitle}
      </h1>

      {error && (
        <div
          role="alert"
          className="mt-4 rounded-2xl bg-red-50 border border-red-200 p-4"
        >
          <p className="text-red-800">{error}</p>
          <button
            onClick={load}
            className="mt-2 min-h-11 px-4 rounded-full bg-leaf-600 text-white"
          >
            {copy.tryAgain}
          </button>
        </div>
      )}

      {!items && !error && (
        <p className="mt-6 text-leaf-700" role="status">
          {copy.loading}
        </p>
      )}

      {items && items.length === 0 && (
        <div className="mt-8 rounded-3xl bg-white border border-leaf-100 p-8 text-center shadow-soft">
          <Icon n="leaf" className="w-10 h-10 mx-auto text-leaf-500" />
          <p className="mt-2 text-lg font-semibold">{copy.noConversations}</p>
          <p className="text-ink/70">{copy.firstQuestion}</p>
        </div>
      )}

      <ul className="mt-5 space-y-3">
        {items?.map(c => (
          <li
            key={c.id}
            className="rounded-2xl bg-white border border-leaf-100 shadow-sm p-3 flex items-center gap-3"
          >
            <button
              onClick={() => open(c.id)}
              disabled={busy === c.id}
              className="flex-1 min-w-0 text-left min-h-12 rounded-xl px-2 hover:bg-leaf-50"
            >
              <span className="block font-semibold truncate">{c.title}</span>
              <span className="block text-sm text-ink/60">
                {fmt(c.when, language)}
              </span>
            </button>

            {confirm === c.id ? (
              <div className="flex gap-2 items-center">
                <span className="text-sm">{copy.delete}</span>
                <button
                  onClick={() => del(c.id)}
                  className="min-h-11 px-3 rounded-full bg-red-700 text-white"
                >
                  {copy.yes}
                </button>
                <button
                  onClick={() => setConfirm(null)}
                  className="min-h-11 px-3 rounded-full border border-leaf-200"
                >
                  {copy.no}
                </button>
              </div>
            ) : (
              <button
                onClick={() => setConfirm(c.id)}
                aria-label={`${copy.delete} ${c.title}`}
                className="min-h-11 w-11 grid place-items-center rounded-full text-red-800 hover:bg-red-50"
              >
                <Icon n="trash" />
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
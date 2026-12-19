import { useCallback, useRef, useState } from 'react'
import { api, ApiError } from '../api'
import type { Msg } from '../types'

export interface ChatError { text: string; retry: string; code?: string }

export function useChat() {
  const [messages, setMessages] = useState<Msg[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ChatError | null>(null)
  const cid = useRef<string | null>(null)
  const inflight = useRef(false)

  /** One question at a time. A second send while one is pending used to run with a still-empty conversation id and split the conversation in two. */
  const send = useCallback(async (text: string, language: string, viaVoice = false, detectedLanguage?: string): Promise<Msg | null> => {
    const t = text.trim(); if (!t || inflight.current) return null
    inflight.current = true; setError(null); setLoading(true)
    setMessages(m => [...m, { id: Math.random().toString(36).slice(2), role: 'user', text: t, viaVoice, language }])
    try {
      const r = await api.chat(t, cid.current, language, detectedLanguage)
      cid.current = r.conversationId; setConversationId(r.conversationId)
      setMessages(m => [...m, r.msg]); return r.msg
    } catch (e: any) { setError({ text: e?.message ?? 'Could not get an answer.', retry: t, code: e instanceof ApiError ? e.code : undefined }); return null }
    finally { inflight.current = false; setLoading(false) }
  }, [])

  const load = useCallback((id: string, msgs: Msg[]) => { cid.current = id; setConversationId(id); setMessages(msgs); setError(null) }, [])
  const reset = useCallback(() => { cid.current = null; setConversationId(null); setMessages([]); setError(null) }, [])
  return { messages, conversationId, loading, error, send, load, reset, dismissError: () => setError(null) }
}

// MOCKED api and speaker: AI speaking defaults to ON, stays visible and user-controllable; the text answer is on screen before speech finishes.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./api', () => ({ ApiError: class extends Error {}, api: { health: vi.fn(async () => true), transcribe: vi.fn(),
  chat: vi.fn(async (_t: string, _c: unknown, language: string) => ({ conversationId: 'c1', msg: { id: 'a' + Math.random(), role: 'assistant', text: 'ANSWER-VISIBLE', language, responseLanguage: language, speechChunks: ['ANSWER-VISIBLE'] } })) } }))
const speak = vi.fn((..._a: unknown[]) => new Promise<void>(() => {}))      // never resolves: the UI must not wait for it
vi.mock('./hooks/useSpeaker', () => ({ useSpeaker: () => ({ busyId: null, playingId: null, error: null, notice: null, blocked: false, engine: 'none', phase: 'idle', chunk: 0, total: 0, speak, stop: vi.fn() }) }))
import App from './App'
import { examplesFor } from './lang'

beforeEach(() => { localStorage.setItem('annadaatha-language', 'te'); speak.mockClear(); Element.prototype.scrollIntoView = vi.fn() }); afterEach(cleanup)

describe('AI speaking default', () => {
  it('is checked by default, visible, speaks automatically, shows the text first, and can be switched off', async () => {
    render(<App />); fireEvent.click(await screen.findByText(examplesFor('te')[0]))
    expect(await screen.findByText('ANSWER-VISIBLE')).toBeTruthy()                        // text visible although speak() never resolves
    const box = (await screen.findByRole('checkbox')) as HTMLInputElement; expect(box.checked).toBe(true)
    const answers = () => speak.mock.calls.filter(c => !String(c[0]).startsWith('welcome:'))
    await waitFor(() => expect(answers()).toHaveLength(1)); expect(answers()[0][2]).toBe('te')
    fireEvent.click(box); expect(box.checked).toBe(false)                                  // not hard-coded read-only
    const input = document.getElementById('q') as HTMLInputElement; fireEvent.change(input, { target: { value: 'next question' } }); await act(async () => { fireEvent.submit(input.closest('form')!) })
    await screen.findAllByText('ANSWER-VISIBLE'); expect(answers()).toHaveLength(1)  // off means off
  })
})

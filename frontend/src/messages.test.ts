// REAL logic, no mocks: every farmer-facing string exists in all six languages, is written in the right script, and the owner-supplied greetings are verbatim.
import { describe, expect, it } from 'vitest'
import { LANGUAGES } from './lang'
import { MSG, REASON_KEY, SIGNATURE, YES_NO, speakable, WELCOME, msg, type MsgKey } from './messages'
import { median, speechThreshold } from './speech/vad'

const RANGE: Record<string, [number, number] | null> = { en: null, hi: [0x900, 0x97f], te: [0xc00, 0xc7f], ta: [0xb80, 0xbff], kn: [0xc80, 0xcff], ml: [0xd00, 0xd7f] }
const letters = (s: string) => [...s].filter(c => /\p{L}/u.test(c))

const inScript = (s: string, l: string): number => {
  const r = RANGE[l]
  const ls = letters(s)

  if (ls.length === 0) return 0

  if (r) {
    return ls.filter(
      c => c.codePointAt(0)! >= r[0] && c.codePointAt(0)! <= r[1]
    ).length / ls.length
  }

  return ls.filter(c => c.charCodeAt(0) < 128).length / ls.length
}

describe('welcome greetings', () => {
  it('exist for all six languages, mostly in the language\'s own script', () => {
    for (const { code } of LANGUAGES) { expect(WELCOME[code].length).toBeGreaterThan(20); expect(inScript(WELCOME[code], code) >= (code === 'en' ? 1 : 0.9)).toBe(true) }
  })
  it('Telugu and Hindi are exactly the owner-supplied texts', () => {
    expect(WELCOME.te).toBe('నమస్కారం! 🙏 మీకు ఏ విధంగా సహాయపడగలను? మీ పంటకు సంబంధించిన సమస్యలు లేదా సందేహాలను నాతో పంచుకోండి.')
    expect(WELCOME.hi).toBe('नमस्कार! 🙏 मैं आपकी क्या सहायता कर सकता हूँ? अपनी फसल से जुड़ी समस्याएँ या सवाल मुझे बताइए।')
  })
  it('speech text has no emoji but keeps the words', () => { for (const { code } of LANGUAGES) { const t = speakable(WELCOME[code]); expect(t.includes('🙏')).toBe(false); expect(t.length).toBeGreaterThan(20) } })
})

describe('localized messages', () => {
  const keys = Object.keys(MSG.en) as MsgKey[]
  it('every language has every key, non-empty, and in its own script', () => {
    for (const { code } of LANGUAGES) for (const k of keys) { const v = MSG[code][k]; expect(typeof v).toBe('string'); expect(v.length).toBeGreaterThan(3); expect(inScript(v, code) >= (code === 'en' ? 1 : 0.85)).toBe(true) }
  })
  it('regional-language messages are never the English text', () => { for (const { code } of LANGUAGES) if (code !== 'en') for (const k of keys) expect(MSG[code][k] === MSG.en[k]).toBe(false) })
  it('every server reason code maps to a message', () => { for (const k of Object.values(REASON_KEY)) expect(keys.includes(k)).toBe(true) })
  it('unknown codes fall back to the supplied text, then to a generic message in the SAME language', () => {
    expect(msg('te', 'something_else', 'raw text')).toBe('raw text'); expect(msg('te', 'nope')).toBe(MSG.te.generic); expect(msg('ta', 'network')).toBe(MSG.ta.network)
  })
})

describe('voice-activity helpers', () => {
  it('median ignores a single loud frame in the calibration window (the old max did not)', () => { expect(median([0.002, 0.002, 0.2, 0.003, 0.002])).toBe(0.002) })
  it('threshold has an absolute minimum so a silent room does not make every sound "speech"', () => { expect(speechThreshold(0)).toBe(0.01); expect(speechThreshold(0.02)).toBeGreaterThan(0.04) })
  it('median of nothing is 0', () => { expect(median([])).toBe(0) })
})

describe('signature closing', () => {
  it('is the owner-supplied text in all six languages (NOT RUN in the audit sandbox)', () => {
    expect(SIGNATURE).toEqual({ en: 'Annadaatha Sukheebhava 🙏', hi: 'अन्नदाता सुखीभव 🙏', te: 'అన్నదాత సుఖీభవ 🙏', ta: 'அன்னதாதா சுகீபவ 🙏', kn: 'ಅನ್ನದಾತ ಸುಖೀಭವ 🙏', ml: 'അന്നദാതാ സുഖീഭവ 🙏' })
    for (const { code } of LANGUAGES) { expect(YES_NO[code].yes.length).toBeGreaterThan(0); expect(YES_NO[code].no.length).toBeGreaterThan(0) }
  })
})

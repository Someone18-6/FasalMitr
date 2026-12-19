// Pure helpers for browser-side voice-activity detection (kept apart from React so they can be unit-tested).
export const MIN_THRESHOLD = 0.01
/** RMS above which a frame counts as speech: 2.5x the calibrated noise floor, but never below an absolute minimum. */
export const speechThreshold = (floor: number) => Math.max(MIN_THRESHOLD, floor * 2.5)
/** Median, not max: one loud click (or the farmer starting to speak at once) in the 400 ms calibration window must not become the "noise floor". */
export const median = (xs: number[]) => { if (!xs.length) return 0; const s = [...xs].sort((a, b) => a - b); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2 }

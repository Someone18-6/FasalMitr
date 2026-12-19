import { useState, type FormEvent } from 'react'
import { api } from '../api'
import type { RiskCase } from '../types'

const CROPS = ['rice', 'tomato', 'chilli', 'cotton', 'groundnut', 'wheat', 'mango']
const STAGES = ['seedling', 'vegetative', 'flowering', 'fruiting', 'grain_fill', 'maturity']
const OBS_OPTIONS = [
  'spots', 'lesions', 'powder', 'insects', 'webbing', 'curling', 'spreading',
  'wilting', 'waterlogging', 'dry_soil', 'uniform_yellowing', 'tip_burn',
]

export default function LeafScreen() {
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [crop, setCrop] = useState('rice')
  const [stage, setStage] = useState('flowering')
  const [village, setVillage] = useState('Hyderabad North')
  const [plotId, setPlotId] = useState('PLOT-A1')
  const [obs, setObs] = useState<string[]>([])
  const [notes, setNotes] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<RiskCase | null>(null)

  const toggleObs = (item: string) =>
    setObs(prev => (prev.includes(item) ? prev.filter(x => x !== item) : [...prev, item]))

  const onFile = (f: File | null) => {
    setFile(f)
    setResult(null)
    setError(null)
    setPreview(f ? URL.createObjectURL(f) : null)
  }

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!file) { setError('Please upload a leaf photo first.'); return }
    setLoading(true)
    setError(null)
    try {
      const fd = new FormData()
      fd.append('image', file)
      fd.append('crop', crop)
      fd.append('growth_stage', stage)
      fd.append('village', village)
      fd.append('plot_id', plotId)
      fd.append('observations', obs.join(','))
      fd.append('farmer_notes', notes)
      const data = await api.screenCrop(fd)
      setResult(data)
    } catch (err: any) {
      setError(err?.message || 'Screening failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Early Crop Stress Screening</h1>
        <p className="text-sm text-gray-600">
          Combines leaf image quality &amp; screening, 7-day weather history, growth stage, and field observations.
        </p>
      </div>

      <form onSubmit={onSubmit} className="rounded-xl border bg-white p-5 shadow-sm space-y-4">
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block text-sm font-medium">
            Leaf / plant photo
            <input
              type="file"
              accept="image/*"
              onChange={e => onFile(e.target.files?.[0] ?? null)}
              className="mt-1 block w-full text-sm"
            />
          </label>
          {preview && (
            <img src={preview} alt="Leaf preview" className="h-32 w-full object-cover rounded-lg border" />
          )}
        </div>

        <div className="grid sm:grid-cols-4 gap-3">
          <label className="text-sm">
            Crop
            <select value={crop} onChange={e => setCrop(e.target.value)} className="mt-1 w-full border rounded-lg px-2 py-1.5">
              {CROPS.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <label className="text-sm">
            Growth stage
            <select value={stage} onChange={e => setStage(e.target.value)} className="mt-1 w-full border rounded-lg px-2 py-1.5">
              {STAGES.map(s => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
            </select>
          </label>
          <label className="text-sm">
            Village
            <input value={village} onChange={e => setVillage(e.target.value)} className="mt-1 w-full border rounded-lg px-2 py-1.5" />
          </label>
          <label className="text-sm">
            Plot ID
            <input value={plotId} onChange={e => setPlotId(e.target.value)} className="mt-1 w-full border rounded-lg px-2 py-1.5" />
          </label>
        </div>

        <div className="space-y-2">
          <span className="text-sm font-medium">Field observations</span>
          <div className="flex flex-wrap gap-2">
            {OBS_OPTIONS.map(o => (
              <button
                key={o}
                type="button"
                onClick={() => toggleObs(o)}
                className={`px-3 py-1 rounded-full text-xs border ${
                  obs.includes(o) ? 'bg-emerald-700 text-white border-emerald-700' : 'bg-gray-50 text-gray-700'
                }`}
              >
                {o.replace('_', ' ')}
              </button>
            ))}
          </div>
        </div>

        <input
          placeholder="Optional notes (e.g. spreading along field edge)"
          value={notes}
          onChange={e => setNotes(e.target.value)}
          className="w-full border rounded-lg px-3 py-1.5 text-sm"
        />

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-emerald-700 text-white px-5 py-2 text-sm font-medium hover:bg-emerald-800 disabled:opacity-50"
        >
          {loading ? 'Analyzing…' : 'Analyze Risk'}
        </button>
      </form>

      {result && (
        <div className="rounded-xl border bg-white p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">
              Case #{result.id} · {result.crop} ({result.plot_id})
            </h2>
            <div className="flex flex-wrap gap-2 text-xs font-medium">
              <span className="px-2.5 py-0.5 rounded-full bg-gray-100">
                Risk: {Math.round(result.risk_score * 100)}% ({result.risk_level})
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-gray-100">
                Stress: {result.likely_stress_type}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-gray-100">
                Confidence: {Math.round(result.confidence * 100)}%
              </span>
            </div>
          </div>

          {result.uncertainty_flag && (
            <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-sm text-amber-900">
              <strong>Uncertainty flagged:</strong> {result.assessment.uncertainty_reasons.join(' ')}
            </div>
          )}

          {result.vision.needs_retake && (
            <p className="text-sm text-red-700">
              <strong>Photo tip:</strong> {result.vision.notes}
            </p>
          )}

          <div className="grid sm:grid-cols-2 gap-4 text-sm">
            <div>
              <h3 className="font-semibold mb-1">Next verification steps</h3>
              <ul className="list-disc pl-5 space-y-1 text-gray-700">
                {result.assessment.next_verification_steps.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
            <div>
              <h3 className="font-semibold mb-1">Safe IPM actions</h3>
              <ul className="list-disc pl-5 space-y-1 text-gray-700">
                {result.assessment.ipm_actions.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
          </div>

          <p className="text-xs text-gray-500">
            Weather ({result.assessment.weather.source}): {result.assessment.weather.avg_temp_c}°C,{' '}
            {result.assessment.weather.avg_humidity_pct}% humidity, {result.assessment.weather.total_rainfall_mm_7d} mm rain (7d).
            Logged to Hotspots{result.assessment.requires_expert_review ? ' and queued for Expert Review.' : '.'}
          </p>
        </div>
      )}
    </div>
  )
}
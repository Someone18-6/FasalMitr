export interface Source { label: string; url?: string }

export interface PlotZone {
  name: string
  share: number
  area: string
  tip: string
  kind: 'main' | 'veg' | 'border' | 'soil'
  crop_icon?: string
}

export interface VideoScene {
  heading: string
  caption: string
  plant_health: 'healthy' | 'yellowing' | 'spotted' | 'wilting' | 'pests'
  soil_state: 'moist' | 'dry' | 'waterlogged' | 'raised_bed'
  action: 'inspect' | 'drain' | 'irrigate' | 'spray' | 'soil_test' | 'compost' | 'prune' | 'harvest'
  badge: string
}

export type VisualGuideData =
  | {
      mode: 'plot_plan'
      title: string
      dimensions: string
      zones: PlotZone[]
    }
  | {
      mode: 'video_guide'
      title: string
      crop_name: string
      plant_form: 'grain' | 'bush' | 'tall' | 'root' | 'broadleaf'
      scenes: VideoScene[]
    }

export interface Msg {
  id: string; role: 'user' | 'assistant'; text: string
  language?: string; sources?: Source[]; followUps?: string[]; viaVoice?: boolean
  responseLanguage?: string
  speechChunks?: string[]
  mode?: string
  closing?: 'ask' | 'clarify' | 'closed' | 'continue'
  signature?: string
  closingWords?: { yes: string; no: string }
  visual?: VisualGuideData | null
}
export interface ConversationSummary { id: string; title: string; when?: string }
export type Page = 'home' | 'screen' | 'hotspots' | 'review' | 'history' | 'about'

export interface Transcript {
  text: string
  selectedLanguage?: string | null
  detectedLanguage?: string | null
  languageForced: boolean
  transcriptConfidence: number | null
  languageConfidence: number | null
  languageMismatch: string | null
  uncertain: boolean
  closingAnswer?: 'yes' | 'no' | null
  reason?: string | null
  message?: string | null
  uncertainReasons?: string[]
}

export interface Review {
  text: string
  selectedLanguage: string
  detectedLanguage?: string | null
  transcriptConfidence?: number | null
  languageMismatch?: string | null
}

// --- PS-02 Types ---
export interface ImageQuality {
  sharpness: number
  brightness: number
  leaf_coverage: number
  is_usable: boolean
  issues: string[]
}

export interface VisionResult {
  quality: ImageQuality
  top_label: string
  stress_category: string
  confidence: number
  look_alikes: string[]
  needs_retake: boolean
  notes: string
}

export interface RiskAssessment {
  crop: string
  growth_stage: string
  risk_score: number
  risk_level: 'low' | 'moderate' | 'high'
  likely_stress_type: 'biotic' | 'abiotic' | 'mixed_uncertain' | 'low_risk'
  confidence: number
  uncertainty_flag: boolean
  uncertainty_reasons: string[]
  primary_signals: string[]
  next_verification_steps: string[]
  ipm_actions: string[]
  weather: {
    avg_humidity_pct: number
    avg_temp_c: number
    total_rainfall_mm_7d: number
    source: string
  }
  requires_expert_review: boolean
}

export interface RiskCase {
  id: string
  created_at: string
  village: string
  plot_id: string
  lat: number | null
  lon: number | null
  crop: string
  growth_stage: string
  risk_score: number
  risk_level: 'low' | 'moderate' | 'high'
  likely_stress_type: string
  confidence: number
  uncertainty_flag: boolean
  status: string
  vision: VisionResult
  assessment: RiskAssessment
  farmer_notes?: string
  expert_label?: string | null
  expert_notes?: string | null
  reviewed_by?: string | null
  reviewed_at?: string | null
  follow_ups?: { id: string; created_at: string; outcome: string; notes: string }[]
}

export interface Hotspot {
  village: string
  case_count: number
  high_risk_count: number
  pending_review_count: number
  max_risk_score: number
  avg_risk_score: number
  lat: number | null
  lon: number | null
  top_crops: string[]
  scouting_priority: 'urgent' | 'moderate' | 'low'
}
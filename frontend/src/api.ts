// Empty string in dev → relative URLs hit Vite's proxy → forwarded to 127.0.0.1:8000.
// Set VITE_API_BASE_URL to the Railway URL in Vercel's env for production.
const BASE: string = import.meta.env.VITE_API_BASE_URL ?? ''

class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }))
    const msg = typeof body.detail === 'string' ? body.detail : `HTTP ${res.status}`
    throw new ApiError(res.status, msg)
  }
  return res.json() as Promise<T>
}

export interface RiskFlag {
  id: number
  type: string
  dollars_at_risk: number
  severity: 'low' | 'medium' | 'high' | 'critical'
  days_remaining: number | null
  recommended_action: string
  draft_text: string | null
  status: 'open' | 'in_progress' | 'resolved'
  resolved_at: string | null
  resolution_note: string | null
}

export interface Agency {
  id: number
  name: string
  ccn: string | null
  state: string | null
  total_episodes: number
  lupa_episodes: number
  lupa_rate: number
  avg_payment: number
  total_dollar_exposure: number
}

export interface Period {
  id: number
  patient_id: string
  patient_name: string | null
  primary_dx: string | null
  agency_id: number
  agency_name: string
  case_mix_group_code: string
  period_start: string
  period_end: string
  payer_type: string
  visits_completed: number
  visits_scheduled_remaining: number
  visits_needed_for_lupa: number | null
  total_dollars_at_risk: number
  risk_flags: RiskFlag[]
}

export interface AgencySearchResult {
  ccn: string
  name: string
  state: string
  total_episodes: number
  lupa_rate: number
  avg_payment: number
  already_onboarded: boolean
}

export interface FlagTypeBreakdown {
  type: string
  open_count: number
  resolved_count: number
  dollars_open: number
  dollars_recovered: number
}

export interface Metrics {
  total_at_risk_dollars: number
  total_recovered_dollars: number
  flags_open: number
  flags_in_progress: number
  flags_resolved: number
  resolved_this_week: number
  by_type: FlagTypeBreakdown[]
}

export interface DraftActionItem {
  flag_type: string
  draft_text: string
}

export interface IntakeParseResponse {
  patient_name: string | null
  patient_id: string | null
  referral_source: string | null
  primary_dx: string | null
  requested_disciplines: string[] | null
  start_of_care_date: string | null
  payer: string | null
  plan: string | null
  auth_number: string | null
}

export const api = {
  getMetrics: (agencyId?: number | null) =>
    request<Metrics>(agencyId ? `/metrics?agency_id=${agencyId}` : '/metrics'),

  searchAgencies: (q: string) =>
    request<AgencySearchResult[]>(`/agencies/search?q=${encodeURIComponent(q)}`),

  onboardAgency: (ccn: string, periods_count = 7) =>
    request<Agency>('/agencies/onboard', {
      method: 'POST',
      body: JSON.stringify({ ccn, periods_count }),
    }),

  getAgencies: () =>
    request<Agency[]>('/agencies'),

  getAtRisk: (limit = 50) =>
    request<Period[]>(`/periods/at-risk?limit=${limit}`),

  draftAction: (periodId: number) =>
    request<DraftActionItem[]>(`/periods/${periodId}/draft-action`, { method: 'POST' }),

  updateFlag: (flagId: number, status: 'open' | 'in_progress' | 'resolved', resolution_note?: string) =>
    request<RiskFlag>(`/flags/${flagId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status, resolution_note: resolution_note ?? null }),
    }),

  parseReferral: (text: string) =>
    request<IntakeParseResponse>('/intake/parse', {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
}

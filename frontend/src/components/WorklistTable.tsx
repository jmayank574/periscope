import { useState, useEffect } from 'react'
import { api, type Period, type Agency } from '../api'
import { PeriodRow } from './PeriodRow'
import { MetricsBar } from './MetricsBar'
import { AgencyOnboardModal } from './AgencyOnboardModal'
import { SkeletonRows } from './Skeleton'
import { EmptyState } from './EmptyState'

const SEVERITY_LEGEND = [
  { label: 'Critical', dot: 'bg-red-600' },
  { label: 'High',     dot: 'bg-orange-500' },
  { label: 'Medium',   dot: 'bg-amber-500' },
]

export function WorklistTable() {
  const [periods, setPeriods] = useState<Period[] | null>(null)
  const [agencies, setAgencies] = useState<Agency[]>([])
  const [selectedAgencyId, setSelectedAgencyId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [metricsVersion, setMetricsVersion] = useState(0)
  const [showOnboard, setShowOnboard] = useState(false)

  useEffect(() => {
    Promise.all([api.getAtRisk(50), api.getAgencies()])
      .then(([ps, as]) => {
        setPeriods(ps)
        setAgencies(as)
      })
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : 'Failed to load worklist'),
      )
      .finally(() => setLoading(false))
  }, [])

  const handleAllResolved = (periodId: number) => {
    setPeriods((prev) => prev ? prev.filter((p) => p.id !== periodId) : prev)
    setMetricsVersion((v) => v + 1)
  }

  const handleAnyFlagUpdated = () => setMetricsVersion((v) => v + 1)

  const handleAgencyAdded = (newAgency: Agency) => {
    setAgencies((prev) => [...prev, newAgency])
    api.getAtRisk(50).then(setPeriods).catch(() => {})
    setMetricsVersion((v) => v + 1)
  }

  const visiblePeriods = selectedAgencyId === null
    ? (periods ?? [])
    : (periods ?? []).filter((p) => p.agency_id === selectedAgencyId)

  return (
    <section className="max-w-7xl mx-auto px-6 py-8">
      {showOnboard && (
        <AgencyOnboardModal
          onClose={() => setShowOnboard(false)}
          onAgencyAdded={(a) => { handleAgencyAdded(a); setShowOnboard(false) }}
        />
      )}

      {/* Agency filter + Add Agency */}
      <div className="flex items-center gap-2 mb-4">
        <select
          value={selectedAgencyId ?? ''}
          onChange={(e) => setSelectedAgencyId(e.target.value ? Number(e.target.value) : null)}
          className="text-xs border border-stone-200 rounded px-2.5 py-1.5 text-stone-700 bg-white focus:outline-none focus:border-indigo-400 max-w-[260px] truncate"
        >
          <option value="">All Agencies ({agencies.length})</option>
          {agencies.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}{a.state ? ` · ${a.state}` : ''}
            </option>
          ))}
        </select>
        <button
          onClick={() => setShowOnboard(true)}
          className="px-3 py-1.5 rounded text-[11px] font-semibold border border-dashed border-stone-300 text-stone-500 hover:border-indigo-400 hover:text-indigo-600 transition-colors whitespace-nowrap"
        >
          + Add Agency
        </button>
      </div>

      <MetricsBar version={metricsVersion} agencyId={selectedAgencyId} />

      {/* Section label — subordinate to CMS headline, clearly simulated */}
      <div className="flex items-center gap-2.5 mb-4">
        <span className="text-[11px] font-semibold text-stone-600 uppercase tracking-widest">
          Revenue at Risk
        </span>
        <span className="text-[10px] px-1.5 py-0.5 rounded bg-stone-100 text-stone-500 font-medium uppercase tracking-wide border border-stone-200">
          Simulated open book
        </span>
        <span className="hidden sm:block text-[10px] text-stone-400">
          Real per-patient data is PHI — Periscope connects to your EMR in production
        </span>
      </div>

      {error && (
        <div className="mb-4 px-4 py-3 rounded border border-red-200 bg-red-50 text-sm text-red-700">
          {error}
        </div>
      )}

      <div
        className="rounded border border-stone-200 overflow-auto bg-white"
        style={{ maxHeight: 'calc(100vh - 260px)' }}
      >
        <table className="w-full min-w-[700px]">
          <thead className="sticky top-0 z-10 bg-white border-b border-stone-200">
            <tr>
              {/* Rail header spacer */}
              <th className="w-1 p-0" />
              <th className="px-4 py-3 text-left text-[11px] font-semibold text-stone-500 uppercase tracking-widest w-40">
                Patient
              </th>
              <th className="px-4 py-3 text-left text-[11px] font-semibold text-stone-500 uppercase tracking-widest w-28">
                Group
              </th>
              <th className="px-4 py-3 text-left text-[11px] font-semibold text-stone-500 uppercase tracking-widest">
                Top Risk
              </th>
              <th className="px-4 py-3 text-right text-[11px] font-semibold text-stone-500 uppercase tracking-widest w-36">
                $ at Risk
              </th>
              <th className="px-4 py-3 text-right text-[11px] font-semibold text-stone-500 uppercase tracking-widest w-32">
                Visits
              </th>
              <th className="px-4 py-3 text-right text-[11px] font-semibold text-stone-500 uppercase tracking-widest w-28">
                Days Left
              </th>
              <th className="w-10" />
            </tr>
          </thead>
          <tbody className="divide-y divide-stone-100">
            {loading && <SkeletonRows />}
            {!loading && !error && visiblePeriods.length === 0 && <EmptyState />}
            {visiblePeriods.map((p) => (
              <PeriodRow key={p.id} period={p} onAllResolved={handleAllResolved} onAnyFlagUpdated={handleAnyFlagUpdated} />
            ))}
          </tbody>
        </table>
      </div>

      {/* Footer: severity legend left, period count right */}
      {!loading && visiblePeriods.length > 0 && (
        <div className="mt-2 flex items-center justify-between">
          <div className="flex items-center gap-4">
            {SEVERITY_LEGEND.map(({ label, dot }) => (
              <div key={label} className="flex items-center gap-1.5">
                <span className={`w-2 h-2 rounded-full ${dot}`} aria-hidden="true" />
                <span className="text-xs text-stone-400">{label}</span>
              </div>
            ))}
          </div>
          <p className="text-xs text-stone-400">
            {visiblePeriods.length} periods · sorted by dollars at risk
          </p>
        </div>
      )}
    </section>
  )
}

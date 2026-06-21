import { useState } from 'react'
import { ChevronDownIcon } from '@heroicons/react/24/outline'
import { api, type Period, type DraftActionItem } from '../api'
import {
  formatMoney,
  daysClass,
  daysLabel,
  daysUrgent,
  SEVERITY_RAIL,
  topSeverity,
} from '../lib/format'
import { FlagRow } from './FlagRow'

interface Props {
  period: Period
  onAllResolved: (periodId: number) => void
  onAnyFlagUpdated?: () => void
}

export function PeriodRow({ period, onAllResolved, onAnyFlagUpdated }: Props) {
  const [expanded, setExpanded] = useState(false)
  const [drafting, setDrafting] = useState(false)
  const [flags, setFlags] = useState(period.risk_flags)
  const [draftMap, setDraftMap] = useState<Record<string, string>>(() => {
    const m: Record<string, string> = {}
    period.risk_flags.forEach((f) => {
      if (f.draft_text) m[f.type] = f.draft_text
    })
    return m
  })
  const [draftError, setDraftError] = useState<string | null>(null)

  const handleFlagUpdate = (updated: import('../api').RiskFlag) => {
    const next = flags.map((f) => (f.id === updated.id ? updated : f))
    setFlags(next)
    onAnyFlagUpdated?.()
    if (next.every((f) => f.status === 'resolved')) {
      onAllResolved(period.id)
    }
  }

  const handleDraft = async () => {
    if (drafting) return
    setDrafting(true)
    setDraftError(null)
    try {
      const items = await api.draftAction(period.id)
      const m: Record<string, string> = {}
      items.forEach((item: DraftActionItem) => {
        m[item.flag_type] = item.draft_text
      })
      setDraftMap(m)
    } catch (e) {
      setDraftError(e instanceof Error ? e.message : 'Draft failed')
    } finally {
      setDrafting(false)
    }
  }

  const topFlag = flags[0]
  const topDays = topFlag?.days_remaining ?? null
  const topSev = topSeverity(period.risk_flags)
  const railColor = SEVERITY_RAIL[topSev] ?? SEVERITY_RAIL.low
  const dotColor = railColor

  return (
    <>
      <tr
        className={`group cursor-pointer select-none transition-colors duration-75 ${
          expanded ? 'bg-stone-50' : 'hover:bg-stone-50/60'
        }`}
        onClick={() => setExpanded((e) => !e)}
        role="button"
        aria-expanded={expanded}
      >
        {/* Severity status rail — 4px spine, full row height, colored by top flag */}
        <td className={`w-1 p-0 ${railColor}`} />

        {/* Patient name / ID + diagnosis + agency */}
        <td className="px-4 py-3.5">
          <span className="block text-sm font-medium text-stone-900">
            {period.patient_name ?? period.patient_id}
          </span>
          {period.primary_dx && (
            <span className="block text-[10px] text-indigo-600 truncate max-w-[160px]" title={period.primary_dx}>
              {period.primary_dx}
            </span>
          )}
          <span className="block text-[10px] text-stone-400 truncate max-w-[160px]">
            {period.agency_name}
          </span>
        </td>

        {/* CMG code */}
        <td className="px-4 py-3.5">
          <span className="text-[11px] font-semibold font-mono text-stone-500 bg-stone-100 px-1.5 py-0.5 rounded">
            {period.case_mix_group_code}
          </span>
        </td>

        {/* Top risk type — dot echoes the severity rail */}
        <td className="px-4 py-3.5 text-sm text-stone-700">
          <div className="flex items-center gap-2">
            <span
              className={`shrink-0 w-2 h-2 rounded-full ${dotColor}`}
              aria-hidden="true"
            />
            <span className="truncate">{topFlag?.type ?? '—'}</span>
          </div>
          {flags.length > 1 && (
            <span className="text-xs text-stone-400 ml-4">
              +{flags.length - 1} more
            </span>
          )}
        </td>

        {/* Dollars at risk — heaviest element on the row */}
        <td className="px-4 py-3.5 text-right">
          <span className="text-[15px] tabular-nums font-semibold text-stone-900 whitespace-nowrap">
            {formatMoney(period.total_dollars_at_risk)}
          </span>
        </td>

        {/* Visits needed for LUPA */}
        <td className="px-4 py-3.5 text-right">
          <span className="text-sm text-stone-500">
            {period.visits_needed_for_lupa !== null
              ? `${period.visits_needed_for_lupa} needed`
              : '—'}
          </span>
        </td>

        {/* Days remaining — color encodes urgency */}
        <td className="px-4 py-3.5 text-right">
          <div className={`flex items-center justify-end gap-1.5 ${daysClass(topDays)}`}>
            {daysUrgent(topDays) && (
              <span className="shrink-0 w-1.5 h-1.5 rounded-full bg-red-600" aria-hidden="true" />
            )}
            <span className="text-sm tabular-nums">{daysLabel(topDays)}</span>
          </div>
        </td>

        {/* Chevron */}
        <td className="px-4 py-3.5 text-center">
          <ChevronDownIcon
            className={`h-4 w-4 mx-auto transition-transform duration-150 text-stone-300 group-hover:text-stone-500 ${
              expanded ? 'rotate-180 !text-stone-500' : ''
            }`}
          />
        </td>
      </tr>

      {/* Expanded detail panel */}
      {expanded && (
        <tr className="bg-stone-50">
          <td colSpan={8} className="px-4 pb-4 pt-0">
            <div className="border border-stone-200 rounded bg-white p-4 animate-fade-in">
              {draftError && (
                <p className="mb-3 text-xs text-red-600 bg-red-50 border border-red-100 rounded px-3 py-2">
                  {draftError}
                </p>
              )}
              <div>
                {flags.map((flag) => (
                  <FlagRow
                    key={flag.id}
                    flag={flag}
                    draftText={draftMap[flag.type] ?? null}
                    drafting={drafting}
                    onDraft={handleDraft}
                    onFlagUpdate={handleFlagUpdate}
                  />
                ))}
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  )
}

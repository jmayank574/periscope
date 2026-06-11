import { useState } from 'react'
import { CheckCircleIcon, ClockIcon } from '@heroicons/react/24/outline'
import { CheckCircleIcon as CheckCircleSolid } from '@heroicons/react/24/solid'
import type { RiskFlag } from '../api'
import { api } from '../api'
import { formatMoney, SEVERITY_RAIL } from '../lib/format'
import { DraftBlock } from './DraftBlock'
import { Spinner } from './Spinner'

interface Props {
  flag: RiskFlag
  draftText: string | null
  drafting: boolean
  onDraft: () => void
  onFlagUpdate: (updated: RiskFlag) => void
}

const SEVERITY_CHIP: Record<string, string> = {
  critical: 'bg-red-50 text-red-700 border border-red-200',
  high:     'bg-orange-50 text-orange-700 border border-orange-200',
  medium:   'bg-amber-50 text-amber-800 border border-amber-200',
  low:      'bg-stone-50 text-stone-600 border border-stone-200',
}

const STATUS_CHIP: Record<string, string> = {
  open:        'bg-stone-100 text-stone-500',
  in_progress: 'bg-blue-50 text-blue-700 border border-blue-200',
  resolved:    'bg-green-50 text-green-700 border border-green-200',
}

const STATUS_LABEL: Record<string, string> = {
  open:        'Open',
  in_progress: 'In Progress',
  resolved:    'Resolved',
}

export function FlagRow({ flag, draftText, drafting, onDraft, onFlagUpdate }: Props) {
  const [updating, setUpdating] = useState(false)
  const [showNoteInput, setShowNoteInput] = useState(false)
  const [note, setNote] = useState(flag.resolution_note ?? '')

  const chip    = SEVERITY_CHIP[flag.severity] ?? SEVERITY_CHIP.low
  const dotColor = SEVERITY_RAIL[flag.severity] ?? SEVERITY_RAIL.low
  const isResolved = flag.status === 'resolved'

  const update = async (status: 'open' | 'in_progress' | 'resolved', resolutionNote?: string) => {
    if (updating) return
    setUpdating(true)
    try {
      const updated = await api.updateFlag(flag.id, status, resolutionNote)
      onFlagUpdate(updated)
      if (status !== 'resolved') setShowNoteInput(false)
    } finally {
      setUpdating(false)
    }
  }

  const handleResolveClick = () => {
    if (isResolved) {
      update('open')
    } else {
      setShowNoteInput((v) => !v)
    }
  }

  return (
    <div className={`py-3.5 border-b border-stone-100 last:border-0 last:pb-0 first:pt-0 transition-opacity duration-300 ${isResolved ? 'opacity-50' : ''}`}>
      <div className="flex items-start justify-between gap-4">
        {/* Left: severity chip + type + recommended action */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className={`shrink-0 inline-block px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wide ${chip}`}>
              {flag.severity}
            </span>
            <span className={`shrink-0 w-2 h-2 rounded-full ${dotColor}`} aria-hidden="true" />
            <span className={`text-sm font-medium text-stone-900 truncate ${isResolved ? 'line-through' : ''}`}>
              {flag.type}
            </span>
            {flag.status !== 'open' && (
              <span className={`shrink-0 inline-block px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wide ${STATUS_CHIP[flag.status]}`}>
                {STATUS_LABEL[flag.status]}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-stone-500 leading-4">{flag.recommended_action}</p>
          {flag.resolution_note && (
            <p className="mt-1 text-xs text-green-700 bg-green-50 rounded px-2 py-1 border border-green-100">
              {flag.resolution_note}
            </p>
          )}
        </div>

        {/* Right: dollar amount + action buttons */}
        <div className="shrink-0 flex items-center gap-2">
          <span className="text-[15px] tabular-nums font-semibold text-stone-900 whitespace-nowrap">
            {formatMoney(flag.dollars_at_risk)}
          </span>

          {/* In Progress toggle */}
          {!isResolved && (
            <button
              type="button"
              onClick={() => update(flag.status === 'in_progress' ? 'open' : 'in_progress')}
              disabled={updating}
              title={flag.status === 'in_progress' ? 'Mark open' : 'Mark in progress'}
              className={`p-1.5 rounded border transition-colors disabled:opacity-40 ${
                flag.status === 'in_progress'
                  ? 'bg-blue-50 border-blue-200 text-blue-600'
                  : 'border-stone-200 text-stone-400 hover:text-blue-500 hover:border-blue-200'
              }`}
            >
              <ClockIcon className="h-4 w-4" />
            </button>
          )}

          {/* Resolve toggle */}
          <button
            type="button"
            onClick={handleResolveClick}
            disabled={updating}
            title={isResolved ? 'Reopen flag' : 'Resolve flag'}
            className={`p-1.5 rounded border transition-colors disabled:opacity-40 ${
              isResolved
                ? 'bg-green-50 border-green-200 text-green-600'
                : 'border-stone-200 text-stone-400 hover:text-green-600 hover:border-green-200'
            }`}
          >
            {updating ? (
              <Spinner />
            ) : isResolved ? (
              <CheckCircleSolid className="h-4 w-4" />
            ) : (
              <CheckCircleIcon className="h-4 w-4" />
            )}
          </button>

          {/* Draft button */}
          {!isResolved && (
            <button
              type="button"
              onClick={onDraft}
              disabled={drafting}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium border transition-colors whitespace-nowrap
                disabled:opacity-50 disabled:cursor-not-allowed
                ${draftText
                  ? 'text-stone-500 border-stone-200 hover:bg-stone-50'
                  : 'text-indigo-600 border-indigo-200 hover:bg-indigo-50'
                }`}
            >
              {drafting ? <><Spinner />Drafting…</> : draftText ? 'Re-draft' : 'Draft action'}
            </button>
          )}
        </div>
      </div>

      {/* Inline resolve note input */}
      {showNoteInput && !isResolved && (
        <div className="mt-2 flex gap-2">
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Add a resolution note (optional)"
            className="flex-1 text-xs px-2.5 py-1.5 border border-stone-200 rounded focus:outline-none focus:border-indigo-400"
            onKeyDown={(e) => {
              if (e.key === 'Enter') update('resolved', note || undefined)
              if (e.key === 'Escape') setShowNoteInput(false)
            }}
            autoFocus
          />
          <button
            type="button"
            onClick={() => update('resolved', note || undefined)}
            disabled={updating}
            className="px-3 py-1.5 text-xs font-medium bg-green-600 text-white rounded hover:bg-green-700 disabled:opacity-50"
          >
            Resolve
          </button>
          <button
            type="button"
            onClick={() => setShowNoteInput(false)}
            className="px-3 py-1.5 text-xs font-medium border border-stone-200 text-stone-500 rounded hover:bg-stone-50"
          >
            Cancel
          </button>
        </div>
      )}

      {draftText && !isResolved && <DraftBlock text={draftText} />}
    </div>
  )
}

import type { RiskFlag } from '../api'
import { formatMoney, SEVERITY_RAIL } from '../lib/format'
import { DraftBlock } from './DraftBlock'
import { Spinner } from './Spinner'

interface Props {
  flag: RiskFlag
  draftText: string | null
  drafting: boolean
  onDraft: () => void
}

// Filled tint chips — real status signals, not whispers
const CHIP: Record<string, string> = {
  critical: 'bg-red-50 text-red-700 border border-red-200',
  high:     'bg-orange-50 text-orange-700 border border-orange-200',
  medium:   'bg-amber-50 text-amber-800 border border-amber-200',
  low:      'bg-stone-50 text-stone-600 border border-stone-200',
}

const CHIP_LABEL: Record<string, string> = {
  critical: 'Critical',
  high:     'High',
  medium:   'Medium',
  low:      'Low',
}

export function FlagRow({ flag, draftText, drafting, onDraft }: Props) {
  const chip = CHIP[flag.severity] ?? CHIP.low
  const dotColor = SEVERITY_RAIL[flag.severity] ?? SEVERITY_RAIL.low
  const hasDraft = !!draftText

  return (
    <div className="py-3.5 border-b border-stone-100 last:border-0 last:pb-0 first:pt-0">
      <div className="flex items-start justify-between gap-4">
        {/* Left: chip + dot + type + recommended action */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className={`shrink-0 inline-block px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wide ${chip}`}>
              {CHIP_LABEL[flag.severity] ?? flag.severity}
            </span>
            {/* dot echoes the severity rail color inside the expanded panel */}
            <span className={`shrink-0 w-2 h-2 rounded-full ${dotColor}`} aria-hidden="true" />
            <span className="text-sm font-medium text-stone-900 truncate">{flag.type}</span>
          </div>
          <p className="mt-0.5 text-xs text-stone-500 leading-4">{flag.recommended_action}</p>
        </div>

        {/* Right: dollar amount + draft button */}
        <div className="shrink-0 flex items-center gap-3">
          <span className="text-[15px] tabular-nums font-semibold text-stone-900 whitespace-nowrap">
            {formatMoney(flag.dollars_at_risk)}
          </span>

          <button
            type="button"
            onClick={onDraft}
            disabled={drafting}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium border transition-colors whitespace-nowrap
              disabled:opacity-50 disabled:cursor-not-allowed
              ${hasDraft
                ? 'text-stone-500 border-stone-200 hover:bg-stone-50'
                : 'text-indigo-600 border-indigo-200 hover:bg-indigo-50'
              }`}
          >
            {drafting ? (
              <>
                <Spinner />
                Drafting…
              </>
            ) : hasDraft ? (
              'Re-draft'
            ) : (
              'Draft action'
            )}
          </button>
        </div>
      </div>

      {draftText && <DraftBlock text={draftText} />}
    </div>
  )
}

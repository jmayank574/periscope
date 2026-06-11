import { useState, useEffect } from 'react'
import { api, type Metrics } from '../api'
import { formatMoney } from '../lib/format'

interface Props {
  version: number
  agencyId: number | null
}

function StatCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string
  value: string
  sub?: string
  accent?: 'green' | 'red' | 'blue'
}) {
  const valueColor =
    accent === 'green'
      ? 'text-green-700'
      : accent === 'red'
        ? 'text-red-700'
        : 'text-stone-900'

  return (
    <div className="flex-1 min-w-[140px] bg-white rounded border border-stone-200 px-4 py-3">
      <p className="text-[10px] font-semibold uppercase tracking-widest text-stone-400 mb-1">
        {label}
      </p>
      <p className={`text-[1.35rem] font-semibold tabular-nums leading-none ${valueColor}`}>
        {value}
      </p>
      {sub && (
        <p className="mt-1 text-[10px] text-stone-400 leading-tight">{sub}</p>
      )}
    </div>
  )
}

function TypeBreakdown({ data }: { data: Metrics['by_type'] }) {
  if (data.length === 0) return null
  const maxDollars = Math.max(...data.map((d) => d.dollars_open + d.dollars_recovered), 1)

  return (
    <div className="bg-white rounded border border-stone-200 px-4 py-3">
      <p className="text-[10px] font-semibold uppercase tracking-widest text-stone-400 mb-3">
        By Flag Type
      </p>
      <div className="space-y-2.5">
        {data.map((row) => {
          const total = row.dollars_open + row.dollars_recovered
          const recoveredPct = total > 0 ? (row.dollars_recovered / total) * 100 : 0
          const openPct = total > 0 ? (row.dollars_open / total) * 100 : 0
          const barWidth = (total / maxDollars) * 100

          return (
            <div key={row.type}>
              <div className="flex items-center justify-between mb-1 gap-2">
                <span className="text-xs text-stone-700 truncate">{row.type}</span>
                <div className="shrink-0 flex items-center gap-2 text-[10px] text-stone-400">
                  {row.open_count > 0 && (
                    <span>{row.open_count} open · {formatMoney(row.dollars_open)}</span>
                  )}
                  {row.resolved_count > 0 && (
                    <span className="text-green-600">{row.resolved_count} resolved · {formatMoney(row.dollars_recovered)}</span>
                  )}
                </div>
              </div>
              <div
                className="h-1.5 rounded-full bg-stone-100 overflow-hidden"
                style={{ width: `${barWidth}%`, minWidth: '20%' }}
              >
                <div className="h-full flex">
                  {recoveredPct > 0 && (
                    <div
                      className="h-full bg-green-400"
                      style={{ width: `${recoveredPct}%` }}
                    />
                  )}
                  {openPct > 0 && (
                    <div
                      className="h-full bg-red-300"
                      style={{ width: `${openPct}%` }}
                    />
                  )}
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function MetricsBar({ version, agencyId }: Props) {
  const [metrics, setMetrics] = useState<Metrics | null>(null)

  useEffect(() => {
    api.getMetrics(agencyId).then(setMetrics).catch(() => {})
  }, [version, agencyId])

  if (!metrics) return null

  const totalFlags = metrics.flags_open + metrics.flags_in_progress + metrics.flags_resolved
  const recoveryRate =
    totalFlags > 0 ? Math.round((metrics.flags_resolved / totalFlags) * 100) : 0

  return (
    <div className="mb-4 space-y-2">
      <div className="flex flex-wrap gap-2">
        <StatCard
          label="$ Still at Risk"
          value={formatMoney(metrics.total_at_risk_dollars)}
          sub={`${metrics.flags_open} open · ${metrics.flags_in_progress} in progress`}
          accent="red"
        />
        <StatCard
          label="$ Recovered"
          value={formatMoney(metrics.total_recovered_dollars)}
          sub={`${metrics.flags_resolved} flags resolved · ${recoveryRate}% of total`}
          accent="green"
        />
        <StatCard
          label="Resolved This Week"
          value={String(metrics.resolved_this_week)}
          sub={metrics.resolved_this_week === 1 ? 'flag' : 'flags'}
          accent="blue"
        />
        <StatCard
          label="Total Flags"
          value={String(totalFlags)}
          sub={`${metrics.flags_resolved} resolved · ${metrics.flags_open + metrics.flags_in_progress} open`}
        />
      </div>
      <TypeBreakdown data={metrics.by_type} />
    </div>
  )
}

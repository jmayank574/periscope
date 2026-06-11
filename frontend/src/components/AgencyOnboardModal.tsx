import { useState, useEffect, useRef } from 'react'
import { XMarkIcon, MagnifyingGlassIcon } from '@heroicons/react/24/outline'
import { CheckCircleIcon } from '@heroicons/react/24/solid'
import { api, type Agency, type AgencySearchResult } from '../api'
import { Spinner } from './Spinner'

interface Props {
  onClose: () => void
  onAgencyAdded: (agency: Agency) => void
}

function formatMoney(n: number) {
  if (n >= 1_000_000) return `$${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `$${(n / 1_000).toFixed(0)}K`
  return `$${n.toFixed(0)}`
}

export function AgencyOnboardModal({ onClose, onAgencyAdded }: Props) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<AgencySearchResult[]>([])
  const [searching, setSearching] = useState(false)
  const [onboardingCcn, setOnboardingCcn] = useState<string | null>(null)
  const [addedCcns, setAddedCcns] = useState<Set<string>>(new Set())
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  useEffect(() => {
    if (query.trim().length < 2) {
      setResults([])
      return
    }
    const t = setTimeout(() => {
      setSearching(true)
      api
        .searchAgencies(query.trim())
        .then(setResults)
        .catch(() => setResults([]))
        .finally(() => setSearching(false))
    }, 300)
    return () => clearTimeout(t)
  }, [query])

  const handleAdd = async (ccn: string) => {
    if (onboardingCcn) return
    setOnboardingCcn(ccn)
    setError(null)
    try {
      const agency = await api.onboardAgency(ccn, 7)
      setAddedCcns((prev) => new Set([...prev, ccn]))
      onAgencyAdded(agency)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Onboarding failed')
    } finally {
      setOnboardingCcn(null)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30"
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
    >
      <div className="bg-white rounded-lg shadow-xl w-full max-w-lg mx-4 flex flex-col max-h-[80vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-stone-200">
          <div>
            <h2 className="text-sm font-semibold text-stone-900">Add Agency</h2>
            <p className="text-[11px] text-stone-400 mt-0.5">Search CMS CY2023 provider data</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-stone-400 hover:text-stone-600 rounded"
          >
            <XMarkIcon className="h-4 w-4" />
          </button>
        </div>

        {/* Search input */}
        <div className="px-5 py-3 border-b border-stone-100">
          <div className="relative">
            <MagnifyingGlassIcon className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-stone-400" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Agency name or CCN…"
              className="w-full pl-8 pr-3 py-2 text-sm border border-stone-200 rounded focus:outline-none focus:border-indigo-400"
            />
            {searching && (
              <span className="absolute right-2.5 top-1/2 -translate-y-1/2">
                <Spinner />
              </span>
            )}
          </div>
        </div>

        {/* Results */}
        <div className="flex-1 overflow-y-auto">
          {error && (
            <p className="mx-5 mt-3 text-xs text-red-600 bg-red-50 border border-red-100 rounded px-3 py-2">
              {error}
            </p>
          )}

          {!searching && query.trim().length >= 2 && results.length === 0 && (
            <p className="px-5 py-6 text-sm text-stone-400 text-center">
              No agencies found for "{query}"
            </p>
          )}

          {query.trim().length < 2 && (
            <p className="px-5 py-6 text-sm text-stone-400 text-center">
              Type at least 2 characters to search
            </p>
          )}

          {results.length > 0 && (
            <ul className="divide-y divide-stone-100">
              {results.map((r) => {
                const isAdded = addedCcns.has(r.ccn) || r.already_onboarded
                const isLoading = onboardingCcn === r.ccn
                return (
                  <li key={r.ccn} className="px-5 py-3 flex items-center gap-3">
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-stone-900 truncate">{r.name}</p>
                      <p className="text-[11px] text-stone-400 mt-0.5">
                        CCN {r.ccn}
                        {r.state && ` · ${r.state}`}
                        {' · '}
                        {r.total_episodes.toLocaleString()} episodes
                        {' · '}
                        {(r.lupa_rate * 100).toFixed(1)}% LUPA rate
                        {' · '}
                        {formatMoney(r.avg_payment)} avg
                      </p>
                    </div>
                    {isAdded ? (
                      <span className="shrink-0 flex items-center gap-1 text-[11px] font-medium text-green-600">
                        <CheckCircleIcon className="h-4 w-4" />
                        Added
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={!!onboardingCcn}
                        onClick={() => handleAdd(r.ccn)}
                        className="shrink-0 flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-indigo-600 text-white rounded hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        {isLoading ? <><Spinner />Adding…</> : 'Add'}
                      </button>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
        </div>

        <div className="px-5 py-3 border-t border-stone-100 text-[10px] text-stone-400">
          7 simulated open periods are generated per agency · real patient data connects via EMR in production
        </div>
      </div>
    </div>
  )
}

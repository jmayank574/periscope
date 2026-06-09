import { useState } from 'react'
import { ChevronDownIcon } from '@heroicons/react/24/outline'
import { api, type IntakeParseResponse } from '../api'
import { Spinner } from './Spinner'

const FIELD_LABELS: Record<keyof IntakeParseResponse, string> = {
  patient_name: 'Patient name',
  patient_id: 'Patient ID',
  referral_source: 'Referring physician',
  primary_dx: 'Primary diagnosis',
  requested_disciplines: 'Disciplines',
  start_of_care_date: 'Start of care',
  payer: 'Payer',
  plan: 'Plan',
  auth_number: 'Auth #',
}

const FIELD_ORDER = Object.keys(FIELD_LABELS) as (keyof IntakeParseResponse)[]

function fieldValue(val: unknown): string | null {
  if (val === null || val === undefined) return null
  if (Array.isArray(val)) return val.join(', ')
  return String(val)
}

export function ReferralPanel() {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [parsing, setParsing] = useState(false)
  const [result, setResult] = useState<IntakeParseResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  const handleParse = async () => {
    if (!text.trim() || parsing) return
    setParsing(true)
    setResult(null)
    setError(null)
    try {
      setResult(await api.parseReferral(text))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Parse failed')
    } finally {
      setParsing(false)
    }
  }

  const handleClear = () => {
    setResult(null)
    setText('')
    setError(null)
  }

  return (
    <section className="max-w-7xl mx-auto px-6 pb-12">
      <div className="border border-stone-200 rounded bg-white overflow-hidden">
        {/* Collapse toggle */}
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="w-full flex items-center justify-between px-4 py-3.5 text-left hover:bg-stone-50 transition-colors"
        >
          <span className="text-[11px] font-semibold text-stone-400 uppercase tracking-widest">
            Parse referral fax
          </span>
          <ChevronDownIcon
            className={`h-4 w-4 text-stone-400 transition-transform duration-150 ${open ? 'rotate-180' : ''}`}
          />
        </button>

        {open && (
          <div className="border-t border-stone-200 p-4 animate-fade-in">
            <p className="mb-3 text-xs text-stone-400">
              Paste a fax transcript or referral note. Claude extracts structured fields.
              No patient data is stored — this uses the public Claude API.
            </p>

            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={6}
              placeholder="Paste referral text here…"
              className="w-full rounded border border-stone-200 bg-stone-50 px-3 py-2.5 text-xs font-mono text-stone-700 placeholder-stone-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 resize-none"
            />

            <div className="mt-3 flex items-center gap-3">
              <button
                type="button"
                onClick={handleParse}
                disabled={!text.trim() || parsing}
                className="inline-flex items-center gap-2 px-4 py-2 rounded bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {parsing ? (
                  <>
                    <Spinner />
                    Parsing…
                  </>
                ) : (
                  'Parse referral'
                )}
              </button>
              {(result || error) && (
                <button
                  type="button"
                  onClick={handleClear}
                  className="text-xs text-stone-400 hover:text-stone-600 transition-colors"
                >
                  Clear
                </button>
              )}
            </div>

            {error && (
              <p className="mt-3 text-xs text-red-600 bg-red-50 border border-red-100 rounded px-3 py-2">
                {error}
              </p>
            )}

            {result && (
              <div className="mt-5 animate-fade-in">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-10 gap-y-3">
                  {FIELD_ORDER.map((key) => {
                    const val = fieldValue(result[key])
                    return (
                      <div key={key} className="flex gap-3 min-w-0">
                        <span className="text-[11px] font-semibold text-stone-400 uppercase tracking-wide shrink-0 w-36 pt-px">
                          {FIELD_LABELS[key]}
                        </span>
                        {val !== null ? (
                          <span className="text-sm text-stone-800 truncate">{val}</span>
                        ) : (
                          <span className="text-sm text-stone-300">—</span>
                        )}
                      </div>
                    )
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  )
}

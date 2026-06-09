import { useState } from 'react'
import { ClipboardDocumentIcon, CheckIcon } from '@heroicons/react/24/outline'
import { SparklesIcon } from '@heroicons/react/24/solid'

interface Props {
  text: string
}

export function DraftBlock({ text }: Props) {
  const [copied, setCopied] = useState(false)

  const copy = async () => {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className="mt-3 rounded border border-indigo-100 bg-indigo-50/40 overflow-hidden animate-fade-in">
      {/* Header bar: label left, copy button right */}
      <div className="flex items-center justify-between px-3 py-2 border-b border-indigo-100/70 bg-indigo-50/60">
        <div className="flex items-center gap-1.5 text-indigo-600">
          <SparklesIcon className="h-3 w-3" aria-hidden="true" />
          <span className="text-[10px] font-semibold uppercase tracking-widest">
            Periscope draft
          </span>
        </div>
        <button
          type="button"
          onClick={copy}
          className="rounded p-1 text-indigo-400 hover:text-indigo-700 hover:bg-indigo-100 transition-colors"
          aria-label="Copy to clipboard"
        >
          {copied ? (
            <CheckIcon className="h-3.5 w-3.5 text-emerald-500" />
          ) : (
            <ClipboardDocumentIcon className="h-3.5 w-3.5" />
          )}
        </button>
      </div>

      {/* Scrollable draft body — capped at 180px so long drafts don't dominate */}
      <div className="px-3 py-2.5 max-h-[180px] overflow-y-auto">
        <p className="text-sm text-stone-700 leading-relaxed whitespace-pre-wrap">{text}</p>
      </div>
    </div>
  )
}

export function Header() {
  return (
    <header className="bg-white border-b border-stone-200">
      {/* 2px indigo hairline — product chrome, not decoration */}
      <div className="h-0.5 bg-indigo-600 w-full" />

      <div className="max-w-7xl mx-auto px-6 py-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            {/* Agency label + authenticity badge */}
            <div className="flex items-center gap-2.5 mb-3">
              <span className="text-[11px] font-semibold text-stone-500 tracking-widest uppercase">
                National Total
              </span>
              <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold tracking-wider uppercase bg-emerald-50 text-emerald-700 border border-emerald-200">
                Real CMS Data — CY2023
              </span>
            </div>

            {/* Hero metric */}
            <div className="flex items-baseline gap-2">
              <span className="text-[2.6rem] font-semibold tracking-tight leading-none text-stone-900 tabular-nums">
                $877M
              </span>
              <span className="text-lg font-medium text-stone-400 leading-none">/yr</span>
              <span className="ml-1.5 text-base font-medium text-stone-600 leading-none">
                LUPA dollar exposure
              </span>
            </div>

            {/* Supporting meta */}
            <p className="mt-2.5 text-xs text-stone-500 leading-5">
              567,015 LUPA periods&ensp;of&ensp;8,248,545 total&ensp;
              <span className="text-stone-300">·</span>&ensp;
              period-level realized rate 6.9%&ensp;
              <span className="text-stone-300">·</span>&ensp;
              beneficiary-level ~18% (MedPAC 2024)
            </p>
          </div>

          {/* Wordmark with scope/radar icon */}
          <div className="shrink-0 flex items-center gap-2 pt-0.5">
            {/* Radar / targeting scope SVG */}
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-5 w-5 text-indigo-600"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.75"
              strokeLinecap="round"
              aria-hidden="true"
            >
              <circle cx="12" cy="12" r="9" />
              <circle cx="12" cy="12" r="5" />
              <circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none" />
              <line x1="12" y1="3" x2="12" y2="7" />
              <line x1="12" y1="17" x2="12" y2="21" />
              <line x1="3" y1="12" x2="7" y2="12" />
              <line x1="17" y1="12" x2="21" y2="12" />
            </svg>
            <div className="flex flex-col">
              <span className="text-sm font-semibold tracking-tight text-stone-900 leading-tight">
                Periscope
              </span>
              <span className="text-[10px] text-stone-400 leading-tight">Revenue Assurance</span>
            </div>
          </div>
        </div>
      </div>
    </header>
  )
}

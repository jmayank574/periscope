export function formatMoney(n: number): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(n)
}

export function daysClass(days: number | null): string {
  if (days === null) return 'text-stone-400'
  if (days < 7) return 'text-red-600 font-semibold'
  if (days < 14) return 'text-amber-600 font-medium'
  return 'text-stone-500'
}

export function daysLabel(days: number | null): string {
  if (days === null) return '—'
  return `${days}d`
}

export function daysUrgent(days: number | null): boolean {
  return days !== null && days < 7
}

// Severity → rail / dot color classes
export const SEVERITY_RAIL: Record<string, string> = {
  critical: 'bg-red-600',
  high: 'bg-orange-500',
  medium: 'bg-amber-500',
  low: 'bg-stone-300',
}

export function topSeverity(flags: { severity: string }[]): string {
  const rank: Record<string, number> = { critical: 4, high: 3, medium: 2, low: 1 }
  return flags.reduce<string>((top, f) => {
    return (rank[f.severity] ?? 0) > (rank[top] ?? 0) ? f.severity : top
  }, 'low')
}

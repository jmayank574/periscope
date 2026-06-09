function SkeletonCell({
  width,
  align = 'left',
}: {
  width: string
  align?: 'left' | 'right'
}) {
  return (
    <td className="px-4 py-3.5">
      <div
        className={`h-3.5 rounded bg-stone-100 animate-pulse ${align === 'right' ? 'ml-auto' : ''}`}
        style={{ width }}
      />
    </td>
  )
}

export function SkeletonRows() {
  return (
    <>
      {Array.from({ length: 8 }).map((_, i) => (
        <tr key={i} className="border-b border-stone-100 last:border-0">
          {/* severity rail */}
          <td className="w-1 p-0 bg-stone-100" />
          <SkeletonCell width="88px" />
          <SkeletonCell width="52px" />
          <SkeletonCell width="152px" />
          <SkeletonCell width="72px" align="right" />
          <SkeletonCell width="60px" align="right" />
          <SkeletonCell width="40px" align="right" />
          <td className="w-10" />
        </tr>
      ))}
    </>
  )
}

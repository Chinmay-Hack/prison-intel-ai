/** A QR code from rows of "0" and "1". The white border belongs to it: cameras need it. */
export function QrCode({ rows, label }: { rows: string[]; label: string }) {
  const size = rows.length + 8
  const dark = rows.flatMap((row, y) =>
    [...row].flatMap((cell, x) => (cell === '1' ? [`M${x + 4} ${y + 4}h1v1h-1z`] : [])),
  )
  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${size} ${size}`}
      shapeRendering="crispEdges"
      className="aspect-square w-full max-w-80 rounded-md border bg-white"
    >
      <path d={dark.join('')} fill="#000" />
    </svg>
  )
}

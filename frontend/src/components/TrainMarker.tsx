/**
 * TrainMarker — small train SVG that sits 30 units above a station and
 * glides to the next station when x/y change.
 */

interface TrainMarkerProps {
  x: number
  y: number
}

export default function TrainMarker({ x, y }: TrainMarkerProps) {
  // The capsule is 36x22 centered horizontally, 30 units above the station
  const cx = -18
  const cy = -30 - 22
  return (
    <g
      aria-hidden="true"
      style={{
        transform: `translate(${x}px, ${y}px)`,
        transition: 'transform var(--duration-train, 0.9s) var(--ease-out)',
      }}
    >
      {/* Halo / board-cream outline */}
      <rect x={cx - 3} y={cy - 3} width={42} height={28} rx={12} fill="var(--color-board-cream)" />
      {/* Capsule body */}
      <rect x={cx} y={cy} width={36} height={22} rx={9} fill="var(--color-ink)" />
      {/* Three sun-yellow windows */}
      <rect x={cx + 4} y={cy + 6} width={6} height={5} rx={1.5} fill="var(--color-sun-current)" />
      <rect x={cx + 15} y={cy + 6} width={6} height={5} rx={1.5} fill="var(--color-sun-current)" />
      <rect x={cx + 26} y={cy + 6} width={6} height={5} rx={1.5} fill="var(--color-sun-current)" />
    </g>
  )
}

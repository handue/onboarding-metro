/**
 * LateFlag — the red flag for a stop left past its day. Drawn like the rest of the map:
 * flat colour, a thick ink outline with round joins, and a board-coloured halo so it reads on
 * top of any line.
 */

export default function LateFlag({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 20 24" width="20" height="24" aria-hidden="true">
      {/* halo */}
      <path
        d="M4 21.5V3.5 M4.5 4h11.5l-3.2 4.2 3.2 4.2H4.5z"
        fill="none"
        stroke="var(--board)"
        strokeWidth="6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* pole */}
      <path d="M4 21.5V3.5" stroke="var(--ink)" strokeWidth="2.6" strokeLinecap="round" />
      {/* flag */}
      <path
        d="M4.5 4h11.5l-3.2 4.2 3.2 4.2H4.5z"
        fill="var(--color-late)"
        stroke="var(--ink)"
        strokeWidth="2"
        strokeLinejoin="round"
      />
    </svg>
  )
}

/**
 * LatePill — marks a stop left past its day. Drawn like the trains: a rounded pill in flat
 * colour with a board-coloured halo, and a sun-yellow "!" in place of the train's windows.
 */

export default function LatePill({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 26 18" width="100%" height="100%" aria-hidden="true">
      {/* halo, so the pill reads on top of any line */}
      <rect x="0" y="0" width="26" height="18" rx="9" fill="var(--board)" />
      {/* body */}
      <rect x="3" y="3" width="20" height="12" rx="6" fill="var(--color-late)" />
      {/* "!" */}
      <rect x="11.8" y="5.2" width="2.4" height="4.8" rx="1.2" fill="var(--sun)" />
      <circle cx="13" cy="12.2" r="1.3" fill="var(--sun)" />
    </svg>
  )
}

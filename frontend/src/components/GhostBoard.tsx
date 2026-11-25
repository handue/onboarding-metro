/**
 * GhostBoard — shown during the Upload screen.
 * Three horizontal dotted ghost rails (Tools top, People middle, Policies bottom),
 * no stations. SVG viewBox 1000×680 with line-name tags and a map key.
 * The dotted stroke animates to a solid stroke as processing completes.
 */

/** Which rails have been revealed as solid lines (driven by Processing state). */
export interface GhostBoardProps {
  /** Set to true once parsing is fully done to draw the Tools rail solid. */
  toolsRevealed?: boolean
  /** Set to true once extraction is fully done to draw the People rail solid. */
  peopleRevealed?: boolean
  /** Set to true once the map is built to draw the Policies rail solid. */
  policiesRevealed?: boolean
  /** Show only the three line rows in the map key (upload/processing mode). */
  keyLinesOnly?: boolean
}

const VB_W = 1000
const VB_H = 680

// Rail Y positions
const Y_TOOLS = 200
const Y_PEOPLE = 340
const Y_POLICIES = 480

// Rail X extents
const X_START = 80
const X_END = 920

export default function GhostBoard({
  toolsRevealed = false,
  peopleRevealed = false,
  policiesRevealed = false,
  keyLinesOnly = true,
}: GhostBoardProps) {
  const rails = [
    {
      y: Y_TOOLS,
      color: 'var(--color-line-tools)',
      revealed: toolsRevealed,
      label: 'Tools',
      tagX: X_START - 10,
      tagAnchor: 'end' as const,
    },
    {
      y: Y_PEOPLE,
      color: 'var(--color-line-people)',
      revealed: peopleRevealed,
      label: 'People',
      tagX: X_START - 10,
      tagAnchor: 'end' as const,
    },
    {
      y: Y_POLICIES,
      color: 'var(--color-line-policies)',
      revealed: policiesRevealed,
      label: 'Policies',
      tagX: X_START - 10,
      tagAnchor: 'end' as const,
    },
  ]

  // A rough total path length for each horizontal rail (for stroke-dashoffset animation)
  const railLength = X_END - X_START

  return (
    <div
      style={{
        width: '100%',
        height: '100%',
        position: 'relative',
      }}
    >
      <svg
        viewBox={`0 0 ${VB_W} ${VB_H}`}
        style={{ width: '100%', height: '100%', display: 'block' }}
        aria-label="Ghost route — your map appears here once documents are read"
        role="img"
      >
        {rails.map((rail) => {
          const ghostId = `ghost-rail-${rail.label.toLowerCase()}`
          const solidId = `solid-rail-${rail.label.toLowerCase()}`

          return (
            <g key={rail.label}>
              {/* Ghost dotted rail — always visible */}
              <line
                id={ghostId}
                x1={X_START}
                y1={rail.y}
                x2={X_END}
                y2={rail.y}
                stroke="var(--color-todo-stroke)"
                strokeWidth={7}
                strokeDasharray="4 8"
                strokeLinecap="round"
                opacity={rail.revealed ? 0 : 1}
                style={{
                  transition: `opacity var(--duration-progress) var(--ease-out)`,
                }}
              />

              {/* Solid revealed rail — drawn in with stroke-dashoffset animation */}
              <line
                id={solidId}
                x1={X_START}
                y1={rail.y}
                x2={X_END}
                y2={rail.y}
                stroke={rail.color}
                strokeWidth={14}
                strokeLinecap="round"
                strokeDasharray={railLength}
                strokeDashoffset={rail.revealed ? 0 : railLength}
                style={{
                  transition: `stroke-dashoffset 1.2s var(--ease-out)`,
                }}
              />

              {/* Line name tag (aria-hidden; the key carries the name for AT) */}
              <text
                x={rail.tagX}
                y={rail.y + 5}
                textAnchor={rail.tagAnchor}
                fontSize={13}
                fontWeight={800}
                fontFamily="var(--font-family)"
                fill={rail.revealed ? rail.color : 'var(--color-ink-secondary)'}
                aria-hidden="true"
                style={{
                  transition: `fill var(--duration-color) var(--ease-out)`,
                }}
              >
                {rail.label}
              </text>
            </g>
          )
        })}
      </svg>

      {/* Map key — bottom-right inside the board */}
      <div
        aria-label="Map key"
        style={{
          position: 'absolute',
          bottom: 16,
          right: 20,
          background: 'var(--color-board-cream)',
          border: '1.5px solid var(--color-rule-tan)',
          borderRadius: 'var(--rounded-lg)',
          padding: '12px 16px',
          display: 'grid',
          gridTemplateColumns: '1fr',
          gap: 6,
          minWidth: 110,
        }}
      >
        {/* Three line swatches */}
        {[
          { color: 'var(--color-line-tools)', name: 'Tools' },
          { color: 'var(--color-line-people)', name: 'People' },
          { color: 'var(--color-line-policies)', name: 'Policies' },
        ].map(({ color, name }) => (
          <div key={name} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <div
              style={{
                width: 24,
                height: 7,
                borderRadius: 'var(--rounded-pill)',
                background: color,
                flexShrink: 0,
              }}
            />
            <span
              style={{
                fontFamily: 'var(--font-family)',
                fontSize: 'var(--font-size-caption)',
                fontWeight: 'var(--font-weight-caption)',
                color: 'var(--color-ink)',
              }}
            >
              {name}
            </span>
          </div>
        ))}

        {/* Station state rows — hidden when keyLinesOnly is true (upload/processing) */}
        {!keyLinesOnly && (
          <>
            {[
              { label: 'To do', shape: 'todo' },
              { label: 'You are here', shape: 'current' },
              { label: 'Done', shape: 'done' },
              { label: 'Interchange', shape: 'interchange' },
            ].map(({ label, shape }) => (
              <div key={label} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <svg width={16} height={16} viewBox="0 0 16 16" aria-hidden="true">
                  {shape === 'todo' && (
                    <circle
                      cx={8}
                      cy={8}
                      r={6}
                      fill="var(--color-paper-white)"
                      stroke="var(--color-line-tools)"
                      strokeWidth={2.5}
                    />
                  )}
                  {shape === 'current' && (
                    <circle
                      cx={8}
                      cy={8}
                      r={7}
                      fill="var(--color-sun-current)"
                      stroke="var(--color-ink)"
                      strokeWidth={2}
                    />
                  )}
                  {shape === 'done' && (
                    <circle cx={8} cy={8} r={7} fill="var(--color-ink)">
                      <title>Done</title>
                    </circle>
                  )}
                  {shape === 'interchange' && (
                    <circle
                      cx={8}
                      cy={8}
                      r={6}
                      fill="var(--color-paper-white)"
                      stroke="var(--color-ink)"
                      strokeWidth={2.5}
                    />
                  )}
                </svg>
                <span
                  style={{
                    fontFamily: 'var(--font-family)',
                    fontSize: 'var(--font-size-caption)',
                    fontWeight: 'var(--font-weight-caption)',
                    color: 'var(--color-ink)',
                  }}
                >
                  {label}
                </span>
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  )
}

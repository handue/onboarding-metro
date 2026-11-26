/**
 * Header — wordmark "Onboarding Metro", 3-step stepper, optional "Start over" button.
 * Follows DESIGN.md header layout: 3-column grid, min height header-h (76px),
 * 2px ink bottom border.
 */

import React from 'react'
import { useMapStore } from '../store/mapStore'
import { useProgressStore } from '../store/progressStore'
import { onRouteIds } from './MapView'
import { IS_DEMO, loadDemoMap } from '../lib/demo'

/** Overall progress for the new hire: stations done on their route. */
function OverallProgress() {
  const mapData = useMapStore((s) => s.mapData)
  const role = useMapStore((s) => s.role)
  const done = useProgressStore((s) => s.done)
  if (!mapData) return null
  const route = onRouteIds(mapData.stations, role)
  const total = route.size
  const n = done.filter((id) => route.has(id)).length
  const pct = total ? Math.round((n / total) * 100) : 0
  return (
    <div className="overall app-header-centre">
      <div className="overall-text">
        <span className="overall-label">Overall progress</span>
        <span className="overall-count">
          {n} of {total} stations · {pct}%
        </span>
      </div>
      <div
        className="bar"
        role="progressbar"
        aria-label="Overall progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
        aria-valuetext={`${n} of ${total} stations complete`}
      >
        <div className="bar-fill" style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

type Step = 1 | 2 | 3
type View = 'upload' | 'processing' | 'map'

function viewToStep(view: View): Step {
  if (view === 'upload') return 1
  if (view === 'processing') return 2
  return 3
}

const STEPS: { label: string; step: Step }[] = [
  { label: 'Upload', step: 1 },
  { label: 'Processing', step: 2 },
  { label: 'Map', step: 3 },
]

export default function Header() {
  const view = useMapStore((s) => s.view)
  const mode = useMapStore((s) => s.mode)
  const setMode = useMapStore((s) => s.setMode)
  const startOver = useMapStore((s) => s.startOver)
  const currentStep = viewToStep(view)

  return (
    <header
      className="app-header"
      style={{
        minHeight: 'var(--spacing-header-h)',
        padding: '0 var(--spacing-xl)',
        borderBottom: '2px solid var(--color-ink)',
        background: 'var(--color-ground-butter)',
        gap: 'var(--spacing-md)',
      }}
    >
      {/* Visually-hidden h1 for processing and map views (upload has its own visible h1) */}
      {view !== 'upload' && (
        <h1
          style={{
            position: 'absolute',
            width: 1,
            height: 1,
            padding: 0,
            margin: -1,
            overflow: 'hidden',
            clip: 'rect(0,0,0,0)',
            whiteSpace: 'nowrap',
            border: 0,
          }}
        >
          Onboarding Metro
        </h1>
      )}
      {/* Wordmark */}
      <div
        className="app-header-wordmark"
        style={{ display: 'flex', alignItems: 'center', gap: 10 }}
      >
        {/* Metro logo mark — three stacked colored lines */}
        <svg
          width="40"
          height="40"
          viewBox="0 0 40 40"
          aria-hidden="true"
          style={{ flexShrink: 0 }}
        >
          <path
            d="M3 12h18"
            stroke="var(--color-line-tools)"
            strokeWidth="5"
            strokeLinecap="round"
          />
          <path
            d="M3 20h18"
            stroke="var(--color-line-policies)"
            strokeWidth="5"
            strokeLinecap="round"
          />
          <path
            d="M3 28h18"
            stroke="var(--color-line-people)"
            strokeWidth="5"
            strokeLinecap="round"
          />
          <path d="M21 12q6 0 6 8q0 8-6 8" fill="none" stroke="var(--color-ink)" strokeWidth="3" />
          <circle cx="29" cy="20" r="5" fill="#fff" stroke="var(--color-ink)" strokeWidth="3" />
        </svg>
        <div>
          <div
            style={{
              fontFamily: 'var(--font-family)',
              fontSize: 'var(--font-size-title)',
              fontWeight: 'var(--font-weight-title)',
              lineHeight: 'var(--line-height-title)',
              letterSpacing: 'var(--letter-spacing-title)',
              color: 'var(--color-ink)',
            }}
          >
            Onboarding Metro
          </div>
          <div
            style={{
              fontSize: 14,
              fontWeight: 600,
              color: 'var(--color-ink-secondary)',
              lineHeight: 1.1,
            }}
          >
            Northwind Labs
          </div>
        </div>
      </div>

      {/* Centre: the stepper, or the new hire's overall progress once the route exists */}
      {view === 'map' && mode === 'newhire' ? (
        <OverallProgress />
      ) : (
        <nav
          aria-label="Progress"
          className="app-header-centre"
          style={{ display: 'flex', alignItems: 'center', gap: 0 }}
        >
          {STEPS.map(({ label, step }, idx) => {
            const isDone = step < currentStep
            const isActive = step === currentStep

            return (
              <React.Fragment key={step}>
                {/* Step circle */}
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <div
                    aria-current={isActive ? 'step' : undefined}
                    style={{
                      width: 28,
                      height: 28,
                      borderRadius: '50%',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      flexShrink: 0,
                      background: isDone
                        ? 'var(--color-sun-current)'
                        : isActive
                          ? 'var(--color-ink)'
                          : 'transparent',
                      border: isDone
                        ? '2px solid var(--color-ink)'
                        : isActive
                          ? '2px solid var(--color-ink)'
                          : '2px solid var(--color-rule-tan)',
                      color: isDone
                        ? 'var(--color-ink)'
                        : isActive
                          ? 'var(--color-ink-on-dark)'
                          : 'var(--color-ink-secondary)',
                      fontFamily: 'var(--font-family)',
                      fontSize: 13,
                      fontWeight: 800,
                      fontVariantNumeric: 'tabular-nums',
                    }}
                  >
                    {step}
                  </div>
                  <span
                    style={{
                      fontFamily: 'var(--font-family)',
                      fontSize: 'var(--font-size-label)',
                      fontWeight: isActive ? 800 : 600,
                      color: isActive ? 'var(--color-ink)' : 'var(--color-ink-secondary)',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {label}
                  </span>
                </div>

                {/* Connector bar between steps */}
                {idx < STEPS.length - 1 && (
                  <div
                    aria-hidden="true"
                    style={{
                      width: 40,
                      height: 4,
                      borderRadius: 2,
                      background: currentStep > step ? 'var(--color-ink)' : 'var(--color-rule-tan)',
                      margin: '0 8px',
                      flexShrink: 0,
                    }}
                  />
                )}
              </React.Fragment>
            )
          })}
        </nav>
      )}

      {/* Right side: mode toggle (map only) + Start over */}
      <div
        className="app-header-controls"
        style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 12 }}
      >
        {/* Admin / New hire segmented toggle — visible in map view only */}
        {view === 'map' && (
          <div
            role="group"
            aria-label="View mode"
            style={{
              display: 'flex',
              border: '2px solid var(--color-ink)',
              borderRadius: 'var(--rounded-pill)',
              overflow: 'hidden',
            }}
          >
            {(['admin', 'newhire'] as const).map((m) => {
              const label = m === 'admin' ? 'Admin' : 'New hire'
              const isActive = mode === m
              return (
                <button
                  key={m}
                  aria-pressed={isActive}
                  onClick={() => setMode(m)}
                  style={{
                    background: isActive ? 'var(--color-ink)' : 'transparent',
                    color: isActive ? 'var(--color-ink-on-dark)' : 'var(--color-ink)',
                    border: 'none',
                    padding: '0 16px',
                    height: 40,
                    fontFamily: 'var(--font-family)',
                    fontSize: 'var(--font-size-body)',
                    fontWeight: 700,
                    cursor: 'pointer',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {label}
                </button>
              )
            })}
          </div>
        )}

        {view !== 'upload' && (
          <button
            onClick={
              IS_DEMO
                ? () => {
                    void loadDemoMap()
                  }
                : startOver
            }
            style={{
              background: 'transparent',
              color: 'var(--color-ink)',
              border: '2px solid var(--color-ink)',
              borderRadius: 'var(--rounded-lg)',
              padding: '0 18px',
              height: 44,
              fontFamily: 'var(--font-family)',
              fontSize: 15,
              fontWeight: 700,
              cursor: 'pointer',
              transition: `background var(--duration-color) var(--ease-out)`,
              whiteSpace: 'nowrap',
            }}
            onMouseEnter={(e) => {
              ;(e.currentTarget as HTMLButtonElement).style.background = 'var(--color-board-cream)'
            }}
            onMouseLeave={(e) => {
              ;(e.currentTarget as HTMLButtonElement).style.background = 'transparent'
            }}
          >
            Start over
          </button>
        )}
      </div>
    </header>
  )
}

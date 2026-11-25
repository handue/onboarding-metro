/**
 * MapView — the map screen: board, review dock and new-hire panel.
 *
 * Renders:
 * - Three solid rails on the board (Tools, People, Policies)
 * - "Sample data" banner in the dock when isSampleData is true
 * - StationPanel for the selected station in the dock
 */

import { useEffect, useMemo, useState } from 'react'
import { useMapStore } from '../store/mapStore'
import { useProgressStore } from '../store/progressStore'
import MapBoard from './MapBoard'
import StationPanel from './StationPanel'
import ReviewDock from './ReviewDock'
import RolePicker from './RolePicker'
import { computeLayout } from '../layout/computeLayout'
import type { MapStation, Role } from '../types/map'

/** Pure helper: returns ids of stations on the given role's route */
export function onRouteIds(stations: MapStation[], role: Role): Set<string> {
  if (role === 'All') return new Set(stations.map((s) => s.id))
  return new Set(
    stations.filter((s) => s.roles.includes(role) || s.roles.includes('All')).map((s) => s.id),
  )
}

export default function MapView() {
  const view = useMapStore((s) => s.view)
  const mode = useMapStore((s) => s.mode)
  const mapData = useMapStore((s) => s.mapData)
  const isSampleData = useMapStore((s) => s.isSampleData)
  const sampleReason = useMapStore((s) => s.sampleReason)
  const publishedAt = useMapStore((s) => s.publishedAt)
  const role = useMapStore((s) => s.role)
  const setRole = useMapStore((s) => s.setRole)

  const done = useProgressStore((s) => s.done)
  const checked = useProgressStore((s) => s.checked)
  const syncMap = useProgressStore((s) => s.syncMap)
  const toggleTask = useProgressStore((s) => s.toggleTask)
  const completeStation = useProgressStore((s) => s.completeStation)

  // Sync map key when mapData changes
  useEffect(() => {
    if (mapData) syncMap(mapData)
  }, [mapData, syncMap])

  // All stations sorted by layout column
  const allRouteOrder = useMemo(() => {
    if (!mapData) return []
    const layout = computeLayout(mapData, { width: 1000, height: 680 })
    const colMap = new Map(layout.stations.map((s) => [s.id, s.column]))
    return [...mapData.stations].sort((a, b) => (colMap.get(a.id) ?? 0) - (colMap.get(b.id) ?? 0))
  }, [mapData])

  // On-route set for new-hire role filter
  const onRouteSet = useMemo(() => {
    if (!mapData || mode !== 'newhire') return null
    return onRouteIds(mapData.stations, role)
  }, [mapData, mode, role])

  // routeOrder: in newhire mode, only on-route stations
  const routeOrder = useMemo(() => {
    if (onRouteSet === null) return allRouteOrder
    return allRouteOrder.filter((s) => onRouteSet.has(s.id))
  }, [allRouteOrder, onRouteSet])

  // dimmedIds: stations off route (newhire mode only)
  const dimmedIds = useMemo(() => {
    if (!mapData || mode !== 'newhire' || onRouteSet === null) return undefined
    return new Set(mapData.stations.filter((s) => !onRouteSet.has(s.id)).map((s) => s.id))
  }, [mapData, mode, onRouteSet])

  const doneSet = useMemo(() => new Set(done), [done])

  // currentId: first not-done station in route order
  const currentId = useMemo(() => {
    return routeOrder.find((s) => !doneSet.has(s.id))?.id ?? null
  }, [routeOrder, doneSet])

  const [selectedId, setSelectedId] = useState<string | null>(null)

  // Select current station on load and after a completion changes currentId
  useEffect(() => {
    if (currentId !== null) setSelectedId(currentId)
  }, [currentId])

  // If selected station goes off-route after a role change, switch to current
  useEffect(() => {
    if (mode !== 'newhire' || !onRouteSet) return
    if (selectedId !== null && !onRouteSet.has(selectedId)) {
      setSelectedId(currentId)
    }
  }, [onRouteSet, selectedId, currentId, mode])

  const selectedStation = useMemo(
    () => routeOrder.find((s) => s.id === selectedId) ?? null,
    [routeOrder, selectedId],
  )

  const allDone = routeOrder.length > 0 && routeOrder.every((s) => doneSet.has(s.id))

  // Progress for new-hire bar
  const doneOnRoute = useMemo(
    () => routeOrder.filter((s) => doneSet.has(s.id)).length,
    [routeOrder, doneSet],
  )
  const progressPct =
    routeOrder.length > 0 ? Math.round((doneOnRoute / routeOrder.length) * 100) : 0

  if (view !== 'map') return null

  return (
    <>
      {/* Board area */}
      <div
        className="app-board"
        style={{
          background: 'var(--color-board-cream)',
          border: '2px solid var(--color-ink)',
          borderRadius: 'var(--rounded-xl)',
          padding: '20px 24px',
          boxShadow: 'var(--shadow-board-ambient)',
        }}
      >
        {mapData && (
          <MapBoard
            map={mapData}
            doneIds={doneSet}
            currentId={mode === 'newhire' ? currentId : null}
            selectedId={selectedId}
            onSelect={setSelectedId}
            dimmedIds={dimmedIds}
          />
        )}
      </div>

      {/* Dock */}
      <aside
        aria-label="Map dock"
        className="app-dock"
        style={{
          background: 'var(--color-board-cream)',
          border: '2px solid var(--color-ink)',
          borderRadius: 'var(--rounded-xl)',
          padding: 30,
          boxShadow: 'var(--shadow-board-ambient)',
          gap: 'var(--spacing-lg)',
        }}
      >
        {mode === 'admin' ? (
          /* ---- Admin: ReviewDock ---- */
          <ReviewDock />
        ) : (
          /* ---- New hire: existing dock contents ---- */
          <>
            {/* Role picker */}
            <RolePicker value={role} onChange={setRole} />

            {/* Progress bar */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <p
                style={{
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-caption)',
                  fontVariantNumeric: 'tabular-nums',
                  color: 'var(--color-ink)',
                  margin: 0,
                }}
              >
                {doneOnRoute} of {routeOrder.length} stations · {progressPct}%
              </p>
              <div
                role="progressbar"
                aria-valuenow={doneOnRoute}
                aria-valuemin={0}
                aria-valuemax={routeOrder.length}
                aria-label="Route progress"
                style={{
                  height: 12,
                  borderRadius: 6,
                  background: 'var(--color-track-tan)',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    height: '100%',
                    width: `${progressPct}%`,
                    background: 'var(--color-ink)',
                    borderRadius: 6,
                    transition: 'width 0.3s',
                  }}
                />
              </div>
            </div>

            {/* Draft route note */}
            {!publishedAt && (
              <p
                style={{
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-caption)',
                  color: 'var(--color-ink-secondary)',
                  margin: 0,
                }}
              >
                Draft route — HR has not published it yet.
              </p>
            )}

            {/* Sample data banner */}
            {isSampleData && (
              <div
                role="status"
                style={{
                  background: 'var(--color-ground-butter)',
                  border: '2px solid var(--color-ink)',
                  borderRadius: 'var(--rounded-sm)',
                  padding: '10px 14px',
                  display: 'flex',
                  gap: 8,
                  alignItems: 'flex-start',
                }}
              >
                <span
                  style={{
                    fontFamily: 'var(--font-family)',
                    fontSize: 'var(--font-size-micro)',
                    fontWeight: 'var(--font-weight-micro)',
                    background: 'var(--color-ink)',
                    color: 'var(--color-ink-on-dark)',
                    borderRadius: 'var(--rounded-pill)',
                    padding: '2px 10px',
                    flexShrink: 0,
                    whiteSpace: 'nowrap',
                  }}
                >
                  Sample data
                </span>
                {sampleReason && (
                  <span
                    style={{
                      fontFamily: 'var(--font-family)',
                      fontSize: 'var(--font-size-caption)',
                      fontWeight: 600,
                      color: 'var(--color-ink-secondary)',
                    }}
                  >
                    {sampleReason}
                  </span>
                )}
              </div>
            )}

            {/* Route complete banner */}
            {allDone && (
              <div
                style={{
                  textAlign: 'center',
                  padding: '16px 0',
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-display)',
                  fontWeight: 'var(--font-weight-display)',
                  color: 'var(--color-ink)',
                }}
              >
                Route complete ✓
              </div>
            )}

            {/* Station panel */}
            {selectedStation && mapData && !allDone && (
              <StationPanel
                station={selectedStation}
                stopIndex={routeOrder.findIndex((s) => s.id === selectedStation.id) + 1}
                stopCount={routeOrder.length}
                isDone={doneSet.has(selectedStation.id)}
                isCurrent={selectedStation.id === currentId}
                checked={
                  checked[selectedStation.id] ?? Array(selectedStation.tasks.length).fill(false)
                }
                onToggle={(i) => toggleTask(selectedStation.id, i, selectedStation.tasks.length)}
                onComplete={() => completeStation(selectedStation.id)}
                nextName={(() => {
                  const i = routeOrder.findIndex((s) => s.id === selectedStation.id)
                  const next = routeOrder.slice(i + 1).find((s) => !doneSet.has(s.id))
                  return next?.name ?? null
                })()}
                currentName={routeOrder.find((s) => s.id === currentId)?.name ?? null}
                onGoToCurrent={currentId ? () => setSelectedId(currentId) : undefined}
              />
            )}

            {/* Fallback when no station is selected and not all done */}
            {!selectedStation && mapData && !allDone && (
              <p
                style={{
                  fontFamily: 'var(--font-family)',
                  fontSize: 'var(--font-size-body)',
                  color: 'var(--color-ink-secondary)',
                }}
              >
                Select a station on the map to see its details.
              </p>
            )}
          </>
        )}
      </aside>
    </>
  )
}

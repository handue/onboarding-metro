/**
 * App — top-level layout: header on top, board area + dock below.
 *
 * Layout follows DESIGN.md:
 *   - Page background: ground-butter
 *   - Header: 76px min height, 2px ink border bottom
 *   - Below header: flex row; board (flex:1) on left, dock (440px) on right, 28px gap
 *   - Outer padding 28px sides, 20px top/bottom for the board area
 *
 * View routing: upload → processing → map (all in-process; no URL router needed)
 */

import { useEffect, useState } from 'react'
import './styles/global.css'
import { useMapStore } from './store/mapStore'
import Header from './components/Header'
import UploadDock from './components/UploadDock'
import ProcessingDock from './components/ProcessingDock'
import MapView from './components/MapView'
import MapBoard from './components/MapBoard'
import './styles/metro.css'
import { IS_DEMO, loadDemoMap } from './lib/demo'
import DemoBanner from './components/DemoBanner'
import type { MapData } from './types/map'

/**
 * How far a line has drawn for a stage of the pipeline.
 * Finished documents count fully (from real events). While a document is being worked on, its
 * share grows smoothly towards 90% based on how long earlier documents took, so the line moves
 * like a route being laid; it never claims a document is finished before the backend says so.
 */
function useStageFraction(
  docs: { status: string; seconds: number | null }[],
  doneStates: string[],
  activeState: string,
  fallbackSeconds: number,
): number {
  const done = docs.filter((d) => doneStates.includes(d.status))
  const activeIdx = docs.findIndex((d) => d.status === activeState)
  // [index of the active document, ms it has been active] — updated by a timer, not during render.
  const [tick, setTick] = useState<[number, number]>([-1, 0])

  useEffect(() => {
    if (activeIdx < 0) return
    const startedAt = performance.now()
    const t = setInterval(() => setTick([activeIdx, performance.now() - startedAt]), 200)
    return () => clearInterval(t)
  }, [activeIdx])

  const total = Math.max(1, docs.length)
  if (activeIdx < 0) return done.length / total
  const times = done.map((d) => d.seconds).filter((x): x is number => x != null && x > 0)
  const expected = times.length ? times.reduce((a, c) => a + c, 0) / times.length : fallbackSeconds
  const elapsed = tick[0] === activeIdx ? tick[1] / 1000 : 0
  const partial = 0.9 * (1 - Math.exp(-elapsed / expected))
  return (done.length + partial) / total
}

function BoardArea() {
  const view = useMapStore((s) => s.view)
  const processing = useMapStore((s) => s.processing)

  // Tools = Docling parsing, People = Granite extraction, Policies = building the map.
  const tools = useStageFraction(processing.parseDocs, ['parsed', 'cached', 'error'], 'parsing', 2)
  const people = useStageFraction(processing.extractDocs, ['done', 'unusable'], 'extracting', 60)

  if (view === 'map') {
    // MapView renders both board and dock itself (they need separate structure)
    return null
  }

  const draw =
    view === 'processing'
      ? {
          tools: processing.step > 1 ? 1 : tools,
          people: processing.step > 2 ? 1 : people,
          policies: processing.step >= 4 ? 1 : processing.step === 3 ? 0.55 : 0,
        }
      : { tools: 0, people: 0, policies: 0 }

  return (
    <div
      className="app-board"
      style={{
        background: 'var(--color-board-cream)',
        border: '2px solid var(--color-ink)',
        borderRadius: 'var(--rounded-xl)',
        padding: '20px 24px',
        boxShadow: 'var(--shadow-board-ambient)',
        position: 'relative',
      }}
    >
      {view === 'upload' && (
        <p className="ghost-note">Your route appears here once the documents are read.</p>
      )}
      <MapBoard draw={draw} />
    </div>
  )
}

export default function App() {
  const view = useMapStore((s) => s.view)
  const setDone = useMapStore((s) => s.setDone)
  const markPublished = useMapStore((s) => s.markPublished)
  const setMode = useMapStore((s) => s.setMode)

  useEffect(() => {
    if (IS_DEMO) {
      void loadDemoMap()
      return
    }
    if (window.location.search.includes('newhire')) {
      void (async () => {
        try {
          const res = await fetch('/api/map')
          if (res.ok) {
            const map = (await res.json()) as MapData
            setDone(map, false, null)
            markPublished(new Date().toISOString())
            setMode('newhire')
          }
        } catch {
          // ignore — the upload screen stays
        }
      })()
    }
  }, [])

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        minHeight: '100vh',
        background: 'var(--color-ground-butter)',
      }}
    >
      {IS_DEMO && <DemoBanner />}
      <Header />

      {/* Main area below the header */}
      <main
        className="app-main"
        style={{
          padding: '20px 28px',
          gap: 28,
          maxWidth: 1560,
          width: '100%',
          margin: '0 auto',
          boxSizing: 'border-box',
        }}
      >
        {view === 'map' ? (
          /* MapView manages its own two-column layout */
          <MapView />
        ) : (
          <>
            <BoardArea />

            {/* Right-hand dock — fixed 440px */}
            <div className="app-dock" style={{}}>
              {view === 'upload' && <UploadDock />}
              {view === 'processing' && <ProcessingDock />}
            </div>
          </>
        )}
      </main>
    </div>
  )
}

/**
 * usePipeline — manages the full parse → extract pipeline driven by real SSE streams.
 *
 * Parse: GET /api/parse  (EventSource)
 * Extract: GET /api/extract  (EventSource, started when parse `done` arrives)
 *
 * Both are GET endpoints streaming SSE. EventSource is the natural fit.
 */

import { useCallback, useRef, useState } from 'react'
import { useMapStore, type AiStats } from '../store/mapStore'
import type { MapData } from '../types/map'
import type { EvalSummary } from '../components/EvalCard'

/** Index of a file in the current document set (uploaded or sample). */
function getFilenameIndex(filename: string): number {
  return useMapStore.getState().documents.findIndex((d) => d.filename === filename)
}

export function usePipeline() {
  const [isStarting, setIsStarting] = useState(false)
  const esRef = useRef<EventSource | null>(null)

  const closeES = useCallback(() => {
    if (esRef.current) {
      esRef.current.close()
      esRef.current = null
    }
  }, [])

  const startExtract = useCallback(() => {
    // Transition store to extract step
    useMapStore.getState().moveToExtract()

    let stats: AiStats = {
      documents: 0,
      pages: 0,
      tasksExtracted: 0,
      flaggedAtExtraction: 0,
      outOfScope: 0,

      groupsAfterMerge: null,
      nearDuplicates: null,
      linked: null,
      conflictCandidates: null,

      conflictsConfirmed: null,
      absorbed: 0,
      stations: 0,
      model: null,
    }

    const es = new EventSource('/api/extract')
    esRef.current = es

    es.onmessage = (e: MessageEvent<string>) => {
      let event: Record<string, unknown>
      try {
        event = JSON.parse(e.data) as Record<string, unknown>
      } catch {
        return
      }

      const type = event.type as string
      const n = (k: string) => (typeof event[k] === 'number' ? (event[k] as number) : 0)

      if (type === 'start') {
        useMapStore
          .getState()
          .setProviderInfo((event.provider as string) ?? '', (event.model as string) ?? '')
        const parsed = useMapStore.getState().processing.parseDocs
        stats = {
          documents: n('total'),
          pages: parsed.reduce((sum, d) => sum + (d.pages ?? 0), 0),
          tasksExtracted: 0,
          flaggedAtExtraction: 0,
          outOfScope: 0,
          groupsAfterMerge: null,
          nearDuplicates: null,
          linked: null,
          conflictCandidates: null,
          conflictsConfirmed: null,
          absorbed: 0,
          stations: 0,
          model: (event.model as string) ?? null,
        }
      } else if (type === 'consolidate_done') {
        stats.groupsAfterMerge = n('groups')
      } else if (type === 'links_done') {
        stats.nearDuplicates = n('near_duplicates')
        stats.linked = n('linked')
      } else if (type === 'conflicts_done') {
        stats.conflictCandidates = n('candidates')
        stats.conflictsConfirmed = n('confirmed')
      } else if (type === 'doc_started') {
        const filename = event.filename as string
        const idx = getFilenameIndex(filename)
        useMapStore.getState().setActiveExtractIndex(idx)
        useMapStore.getState().setExtractDocStatus({ filename, status: 'extracting' })
      } else if (type === 'doc_done') {
        const filename = event.filename as string
        const status: 'done' | 'unusable' = (event.status as string) === 'ok' ? 'done' : 'unusable'
        stats.tasksExtracted += n('stations')
        stats.flaggedAtExtraction += n('needs_review')
        stats.outOfScope += n('skipped_after_day_14')
        useMapStore.getState().setExtractDocStatus({
          filename,
          status,
          stations: (event.stations as number) ?? null,
          needsReview: (event.needs_review as number) ?? null,
          skippedAfterDay14: (event.skipped_after_day_14 as number) ?? null,
          seconds: (event.seconds as number) ?? null,
        })
      } else if (type === 'consolidate_started') {
        // Treat as start of "Build map" step
        useMapStore.getState().moveToBuild()
      } else if (type === 'done') {
        closeES()
        const isSample = !!(event.sample as boolean)
        const mapData = event.map as MapData
        const reason = isSample ? ((event.reason as string) ?? 'Sample data') : null
        const dropped = Array.isArray(event.dropped) ? (event.dropped as string[]) : []
        const evalSummary = event.eval ? (event.eval as EvalSummary) : null
        if (!isSample && mapData?.stations) {
          stats.absorbed = Array.isArray(event.absorbed) ? event.absorbed.length : 0
          stats.stations = mapData.stations.length
          useMapStore.getState().setAiStats({ ...stats })
        } else {
          useMapStore.getState().setAiStats(null)
        }
        useMapStore.getState().setDone(mapData, isSample, reason, dropped, evalSummary)
      }
    }

    es.onerror = () => {
      closeES()
      useMapStore.getState().setError('Connection to server lost. Please try again.')
    }
  }, [closeES])

  const startPipeline = useCallback(() => {
    setIsStarting(true)

    // Switch view to processing
    useMapStore.getState().startProcessing()

    const es = new EventSource('/api/parse')
    esRef.current = es

    es.onmessage = (e: MessageEvent<string>) => {
      let event: Record<string, unknown>
      try {
        event = JSON.parse(e.data) as Record<string, unknown>
      } catch {
        return
      }

      const type = event.type as string

      if (type === 'doc_started') {
        const filename = event.filename as string
        const idx = getFilenameIndex(filename)
        useMapStore.getState().setActiveParseIndex(idx)
        useMapStore.getState().setParseDocStatus({ filename, status: 'parsing' })
      } else if (type === 'doc_done') {
        const filename = event.filename as string
        const isCached = !!(event.cached as boolean)
        const statusRaw = event.status as string
        const status: 'parsed' | 'cached' | 'error' =
          statusRaw === 'error' ? 'error' : isCached ? 'cached' : 'parsed'
        useMapStore.getState().setParseDocStatus({
          filename,
          status,
          pages: (event.pages as number) ?? null,
          seconds: (event.seconds as number) ?? null,
          cached: isCached,
        })
      } else if (type === 'done') {
        closeES()
        setIsStarting(false)
        startExtract()
      }
    }

    es.onerror = () => {
      closeES()
      setIsStarting(false)
      useMapStore.getState().setError('Parse failed. Please try again.')
    }
  }, [closeES, startExtract])

  const loadSampleData = useCallback(async () => {
    try {
      const res = await fetch('/api/sample-map')
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const mapData = (await res.json()) as MapData
      useMapStore.getState().setDone(mapData, true, 'Loaded on request')
    } catch {
      useMapStore.getState().setError('Could not load the sample data. Please try again.')
    }
  }, [])

  return { startPipeline, loadSampleData, isStarting }
}

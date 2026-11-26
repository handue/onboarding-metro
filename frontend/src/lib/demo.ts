import type { MapData } from '../types/map'
import type { EvalSummary } from '../components/EvalCard'
import { useMapStore } from '../store/mapStore'
import { useProgressStore } from '../store/progressStore'

export const IS_DEMO: boolean = import.meta.env.VITE_DEMO === '1'

export function demoUrl(path: string, base: string = import.meta.env.BASE_URL): string {
  return base + 'demo/' + path
}

export async function loadDemoMap(fetchFn: typeof fetch = fetch): Promise<void> {
  try {
    const res = await fetchFn(demoUrl('demo-map.json'))
    const data = (await res.json()) as { map: MapData; eval: EvalSummary | null }
    useProgressStore.getState().reset()
    useMapStore.getState().setDone(data.map, false, null, [], data.eval ?? null)
  } catch {
    useMapStore.getState().setError('Demo data could not be loaded.')
  }
}

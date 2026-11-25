/**
 * progressStore — tracks per-station task progress and completion.
 * Persisted to localStorage under the key `onboarding-metro-progress`.
 */

import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { MapData } from '../types/map'

export interface ProgressState {
  mapKey: string | null
  checked: Record<string, boolean[]>
  done: string[]
}

export interface ProgressStore extends ProgressState {
  syncMap: (map: MapData) => void
  toggleTask: (stationId: string, index: number, total: number) => void
  completeStation: (stationId: string) => void
  reset: () => void
}

export const useProgressStore = create<ProgressStore>()(
  persist(
    (set, get) => ({
      mapKey: null,
      checked: {},
      done: [],

      syncMap: (map: MapData) => {
        const newKey = map.meta.generated_at
        if (get().mapKey !== newKey) {
          set({ mapKey: newKey, checked: {}, done: [] })
        }
      },

      toggleTask: (stationId: string, index: number, total: number) => {
        set((state) => {
          const prev = state.checked[stationId] ?? Array(total).fill(false)
          const next = [...prev]
          next[index] = !next[index]
          return { checked: { ...state.checked, [stationId]: next } }
        })
      },

      completeStation: (stationId: string) => {
        set((state) => {
          if (state.done.includes(stationId)) return state
          return { done: [...state.done, stationId] }
        })
      },

      reset: () => {
        set({ mapKey: null, checked: {}, done: [] })
      },
    }),
    { name: 'onboarding-metro-progress' },
  ),
)

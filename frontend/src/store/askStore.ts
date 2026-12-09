import { create } from 'zustand'
import { IS_DEMO } from '../lib/demo'
import { askGuides } from '../lib/ask'
import type { AskResult } from '../lib/ask'

export type AskMessage =
  | { id: number; who: 'me'; text: string }
  | { id: number; who: 'bot'; text: string; result?: AskResult }

let nextId = 1
let session = 0

interface AskStore {
  messages: AskMessage[]
  pending: boolean
  ask: (question: string, fetchFn?: typeof fetch) => Promise<void>
  clear: () => void
}

export const useAskStore = create<AskStore>((set, get) => ({
  messages: [],
  pending: false,

  ask: async (question, fetchFn = fetch) => {
    const text = question.trim()
    if (!text || get().pending) return

    const meId = nextId++
    set((s) => ({
      messages: [...s.messages, { id: meId, who: 'me', text }],
      pending: true,
    }))

    if (IS_DEMO) {
      const botId = nextId++
      set((s) => ({
        messages: [
          ...s.messages,
          {
            id: botId,
            who: 'bot',
            text: "Asking the guides needs the AI backend, which this view-only demo doesn't run. Start the full app to try it.",
          },
        ],
        pending: false,
      }))
      return
    }

    const mine = session
    try {
      const result = await askGuides(text, fetchFn)
      if (mine !== session) return
      const botId = nextId++
      set((s) => ({
        messages: [...s.messages, { id: botId, who: 'bot', text: result.answer, result }],
        pending: false,
      }))
    } catch {
      if (mine !== session) return
      const botId = nextId++
      set((s) => ({
        messages: [
          ...s.messages,
          {
            id: botId,
            who: 'bot',
            text: "The guides couldn't be reached. Try again in a moment.",
          },
        ],
        pending: false,
      }))
    }
  },

  clear: () => {
    session++
    set({ messages: [], pending: false })
  },
}))

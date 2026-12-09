import type { Owner } from '../types/map'

export interface AskResult {
  found: boolean
  answer: string
  sources: {
    doc: string
    page: number
    quote: string
    match: number
    hr_confirmed: boolean
    differs?: boolean
  }[]
  owner: Owner
  station: string | null
  confirm_with_hr: string[]
  note: string
}

export async function askGuides(
  question: string,
  fetchFn: typeof fetch = fetch,
): Promise<AskResult> {
  try {
    const res = await fetchFn('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
    if (!res.ok) throw new Error('unreachable')
    return (await res.json()) as AskResult
  } catch {
    throw new Error('unreachable')
  }
}

/** Builds and sends the POST /api/progress body. */

export interface ProgressReport {
  hire_id: string
  name: string
  role: string
  start_date: string
  cal_day: number
  done: string[]
  late: string[]
}

export function buildReport(args: {
  hireId: string
  name: string
  role: string
  start: string
  calDay: number
  routeIds: string[]
  done: string[]
  late: Set<string>
}): ProgressReport {
  const routeSet = new Set(args.routeIds)
  return {
    hire_id: args.hireId,
    name: args.name.trim(),
    role: args.role,
    start_date: args.start,
    cal_day: args.calDay,
    done: args.done.filter((id) => routeSet.has(id)),
    late: args.routeIds.filter((id) => args.late.has(id)),
  }
}

export async function sendProgress(
  body: ProgressReport,
  fetchFn: typeof fetch = fetch,
): Promise<boolean> {
  try {
    const res = await fetchFn('/api/progress', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    return res.ok
  } catch {
    return false
  }
}

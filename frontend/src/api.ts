export const stages = {
  profiler: 'Dataset profiling',
  planner: 'Analysis plan',
  data: 'Data extraction',
  visualization: 'Visualization synthesis',
  verification: 'Browser verification',
  done: 'Complete',
  error: 'Error',
}

export interface TraceEvent {
  stage: keyof typeof stages
  message: string
  run_id: string
  detail?: string
}

export interface Run {
  parent_id?: string | null
  run_id: string
  query: string
  plan: Record<string, unknown>
  data: unknown
  profile: Record<string, unknown>
  python: string
  javascript: string
  trace: TraceEvent[]
}

export function isObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function isEvent(value: unknown): value is TraceEvent {
  return isObject(value) && typeof value.stage === 'string' && Object.hasOwn(stages, value.stage)
    && typeof value.message === 'string' && typeof value.run_id === 'string'
    && (value.detail == null || typeof value.detail === 'string')
}

export function errorText(error: unknown) {
  if (error instanceof SyntaxError) return 'The server returned invalid JSON.'
  if (error instanceof TypeError) return 'Cannot reach the analysis service. Check the connection and try again.'
  return error instanceof Error ? error.message : 'Unexpected response from the analysis service.'
}

async function checked(response: Response) {
  if (response.ok) return response
  const body = await response.text()
  let reason = body.trim()
  try {
    const parsed = JSON.parse(body)
    reason = parsed.detail ?? parsed.message ?? reason
  } catch { /* Proxies may return plain text. */ }
  const message = typeof reason === 'string' && !reason.startsWith('<') ? reason.slice(0, 1000) : ''
  throw new Error(message || `Request failed (HTTP ${response.status}). Please try again.`)
}

export async function getProfile(signal: AbortSignal) {
  const profile: unknown = await (await checked(await fetch('/api/profile', { signal }))).json()
  if (!isObject(profile)) throw new Error('The dataset profile was incomplete.')
  return profile
}

export async function getRun(id: string, signal: AbortSignal): Promise<Run> {
  if (!id || id === '.' || id === '..') throw new Error('Invalid run identifier.')
  const response = await checked(await fetch('/api/runs/' + encodeURIComponent(id), { signal }))
  const result = await response.json()
  if (result?.run_id !== id || typeof result.query !== 'string' || !('data' in result)
    || !isObject(result.plan) || !isObject(result.profile) || typeof result.python !== 'string'
    || typeof result.javascript !== 'string' || !Array.isArray(result.trace) || !result.trace.every(isEvent))
    throw new Error('The analysis service returned an incomplete run.')
  return result
}

// Read records across arbitrary HTTP chunk boundaries, including split UTF-8 characters.
export async function readTrace(stream: ReadableStream<Uint8Array>, onEvent: (event: TraceEvent) => void) {
  const reader = stream.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  let id = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      buffer += value ?? ''
      const records = buffer.split(/\r?\n\r?\n/)
      buffer = done ? '' : records.pop()!
      for (const record of records) {
        const line = record.split(/\r?\n/).find(part => part.startsWith('data:'))
        if (!line) continue
        const event: unknown = JSON.parse(line.slice(5))
        if (!isEvent(event) || (id && event.run_id !== id)) throw new Error('Invalid analysis event.')
        id = event.run_id
        onEvent(event)
        if (event.stage === 'error') throw new Error(event.message || 'Analysis failed.')
        if (event.stage === 'done') {
          if (!id) throw new Error('The service omitted the completed run identifier.')
          return id
        }
      }
      if (done) throw new Error('The event stream closed before the analysis completed.')
    }
  } finally {
    void reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

export async function queryRun(query: string, parent: string | undefined,
  signal: AbortSignal, onEvent: (event: TraceEvent) => void) {
  const response = await checked(await fetch('/api/query', {
    method: 'POST', signal,
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ query, parent_id: parent }),
  }))
  if (!response.body) throw new Error('The analysis service returned an empty response.')
  return readTrace(response.body, onEvent)
}

export interface Example {
  run_id: string
  query: string
  title: string
  parent_id: string | null
  preview: boolean
}

const validKey = (key: unknown) => typeof key === 'string' && /^[a-f0-9]{32}$/.test(key)

export async function getExamples(signal: AbortSignal): Promise<Example[]> {
  const rows = await (await checked(await fetch('/api/examples', { signal }))).json()
  if (!Array.isArray(rows) || !rows.every(row => validKey(row?.run_id) &&
    typeof row.query === 'string' && typeof row.title === 'string' &&
    typeof row.preview === 'boolean' && (row.parent_id === null || validKey(row.parent_id))))
    throw new Error('Invalid example metadata.')
  return rows
}

// Return just the missing ancestors, oldest first. Do not retain their data or source.
export async function ancestors(result: Run, known: Set<string>, signal: AbortSignal) {
  const chain: Pick<Run, 'query' | 'run_id' | 'parent_id' | 'trace'>[] = []
  const seen = new Set([result.run_id])
  let id = result.parent_id
  while (id != null) {
    if (!validKey(id) || seen.has(id) || seen.size > 32) throw new Error('Invalid analysis history.')
    if (known.has(id)) break
    seen.add(id)
    const { run_id, parent_id, query, trace }: Run = await getRun(id, signal)
    chain.unshift({ run_id, parent_id, query, trace })
    id = parent_id
  }
  return chain
}

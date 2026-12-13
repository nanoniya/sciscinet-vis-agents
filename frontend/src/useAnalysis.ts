import { useEffect, useRef, useState } from 'react'
import { ancestors, errorText, getRun, queryRun, type Run, type TraceEvent } from './api'

export interface Turn {
  index: number
  query: string
  parent?: string
  started: number
  events: TraceEvent[]
  status: 'working' | 'loading' | 'complete' | 'failed' | 'stopped'
  issue?: string
  completedId?: string
}

export function useAnalysis() {
  const [history, setHistory] = useState<Turn[]>([])
  const [selected, select] = useState<number>()
  const [run, setRun] = useState<Run>()
  const request = useRef<AbortController | null>(null)
  const active = selected === undefined ? undefined : history[selected]
  const busy = active?.status === 'working' || active?.status === 'loading'

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get('run')
    if (id && /^[a-f0-9]{32}$/.test(id)) {
      const turn: Turn = { index: 0, query: 'Opening saved analysis…', completedId: id,
        status: 'loading', started: Date.now(), events: [] }
      setHistory([turn])
      void open(turn)
    }
    return () => { request.current?.abort(); request.current = null }
  }, [])

  function update(index: number, patch: Partial<Turn>) {
    setHistory(previous => previous.map(item => item.index === index ? { ...item, ...patch } : item))
  }

  // Only retain the current data bundle in memory. Reopening history uses the persisted run.
  async function open(turn: Turn) {
    if (request.current) return
    select(turn.index)
    setRun(undefined)
    if (!turn.completedId && turn.status !== 'working') return
    const controller = new AbortController()
    const { signal } = controller
    request.current = controller
    const events = [...turn.events]
    try {
      const id = turn.completedId ?? await queryRun(turn.query, turn.parent, signal, event => {
        if (signal.aborted) return
        events.push(event)
        update(turn.index, { events: [...events] })
      })
      if (signal.aborted) return
      update(turn.index, { status: 'loading', completedId: id, issue: undefined })
      const result = await getRun(id, signal)
      if (signal.aborted) return
      const known = new Set(history.flatMap(t => t.completedId && t.index !== turn.index ? [t.completedId] : []))
      const chain = await ancestors(result, known, signal)
      if (signal.aborted) return
      setRun(result)
      window.history.replaceState(null, '', '?run=' + encodeURIComponent(id))
      const completed: Turn = { ...turn, completedId: id, query: result.query, parent: result.parent_id ?? undefined,
        status: 'complete', issue: undefined, events: result.trace.length ? result.trace : events }
      const prior = chain.map((item, index): Turn => ({
        index, completedId: item.run_id, parent: item.parent_id ?? undefined, query: item.query,
        events: item.trace, started: Date.now(), status: 'complete',
      }))
      setHistory(existing => existing.flatMap(t => t.index === turn.index ? [...prior, completed] : [t])
        .map((t, index) => ({ ...t, index })))
      select(turn.index + prior.length)
    } catch (error) {
      if (!signal.aborted) update(turn.index, { status: 'failed', issue: errorText(error) })
    } finally {
      if (request.current === controller) request.current = null
    }
  }

  function loadExample(id: string, query: string) {
    if (request.current) return
    const existing = history.find(item => item.completedId === id)
    if (existing) return void open(existing)
    const turn: Turn = { index: history.length, completedId: id, query,
      started: Date.now(), status: 'loading', events: [] }
    setHistory(previous => [...previous, turn])
    void open(turn)
  }

  function submit(query: string) {
    if (!query.trim() || request.current) return
    const turn: Turn = {
      index: history.length, query: query.trim(), started: Date.now(),
      parent: run?.run_id ?? active?.parent, events: [], status: 'working',
    }
    setHistory(previous => [...previous, turn])
    void open(turn)
  }

  function stop() {
    if (!active || !request.current) return
    request.current.abort()
    request.current = null
    update(active.index, { status: 'stopped' })
  }

  function reset() {
    if (request.current) return
    window.history.replaceState(null, '', window.location.pathname)
    select(undefined)
    setRun(undefined)
  }

  return { active, history, run, busy, submit, open, stop, reset, loadExample }
}

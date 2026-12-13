import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Check, ChevronLeft, ChevronRight, Copy, RefreshCw, X } from 'lucide-react'
import { isObject, stages, type Run } from './api'
import type { Turn } from './useAnalysis'

export function Drawer({ title, close, children, side = 'right' }: {
  title: string
  close: () => void
  children: ReactNode
  side?: 'left' | 'right'
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = dialog.current!
    node.showModal()
    return () => node.close()
  }, [])
  return <dialog ref={dialog} className={'drawer ' + side} aria-label={title}
    onCancel={close} onClick={event => { if (event.target === dialog.current) close() }}>
    <div className="drawer-body">
      {side === 'right' && <div className="drawer-head flex items-center justify-between">
        <h2>{title}</h2><button className="icon" aria-label="Close drawer" onClick={close}><X size={20}/></button>
      </div>}
      {children}
    </div>
  </dialog>
}

function Source({ name, text }: { name: string, text: string }) {
  const [status, setStatus] = useState('')
  useEffect(() => {
    const timer = window.setTimeout(() => setStatus(''), 2200)
    return () => clearTimeout(timer)
  }, [status])
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setStatus('Copied')
    } catch {
      setStatus('Copy unavailable')
    }
  }
  return <div className="source">
    <div className="source-head flex items-center justify-between">
      <span className="eyebrow">{name}</span>
      <button className="quiet compact" onClick={copy} aria-live="polite">
        {status === 'Copied' ? <Check size={14}/> : <Copy size={14}/>}{status || 'Copy'}
      </button>
    </div>
    <pre className="scroll" tabIndex={0}>{text}</pre>
  </div>
}

export function Profile({ profile, issue, reload }: {
  profile?: Record<string, unknown>
  issue?: string
  reload: () => void
}) {
  if (issue) return <div className="message">
    <p role="alert">{issue}</p>
    <button className="secondary" onClick={reload}><RefreshCw size={15}/>Try again</button>
  </div>
  return profile ? <Source name="Dataset profile" text={JSON.stringify(profile, null, 2)} />
    : <p className="message" role="status">Loading dataset profile…</p>
}

const tabs = ['Events', 'Plan', 'Profile', 'Python', 'JavaScript'] as const

export function Trace({ turn, run, runtimeError }: { turn: Turn, run?: Run, runtimeError?: string }) {
  const [tab, setTab] = useState<typeof tabs[number]>('Events')
  const list = useRef<HTMLOListElement>(null)
  const follow = useRef(true)
  useEffect(() => {
    const node = list.current
    if (node && follow.current) node.scrollTop = node.scrollHeight
  }, [turn.events.length, tab, turn.issue, runtimeError])
  const sources = run && {
    Plan: JSON.stringify(run.plan, null, 2),
    Profile: JSON.stringify(run.profile, null, 2),
    Python: run.python,
    JavaScript: run.javascript,
  }
  return <>
    <div className="trace-meta">
      <p>{turn.query}</p>
      <code>{turn.events[0]?.run_id || turn.completedId}</code>
    </div>
    <div className="tabs flex" role="group" aria-label="Trace sections">
      {tabs.map(name => <button key={name} disabled={!run && name !== 'Events'}
        aria-pressed={tab === name} onClick={() => setTab(name)}>{name}</button>)}
    </div>
    {tab === 'Events' ? <ol className="events scroll" ref={list} tabIndex={0}
      onScroll={({ currentTarget: el }) => { follow.current = el.scrollHeight - el.clientHeight - el.scrollTop < 40 }}>
      {!turn.events.length && turn.status === 'working' && <li>Waiting for the analysis service…</li>}
      {turn.events.map((event, i) => <li key={i} className={event.stage}>
        <h3>{stages[event.stage]}</h3>
        <p>{event.message}</p>
        {event.detail && <details><summary>Details</summary><pre>{event.detail}</pre></details>}
      </li>)}
      {turn.status === 'stopped' && <li>Stopped listening for updates.</li>}
      {turn.issue && turn.issue !== turn.events.at(-1)?.message && <li className="error">{turn.issue}</li>}
      {runtimeError && <li className="error"><h3>Runtime</h3>{runtimeError}</li>}
    </ol> : sources && <Source key={tab} name={tab} text={sources[tab]}/>}
  </>
}

const pageSize = 50

function Table({ rows }: { rows: unknown[] }) {
  const [page, setPage] = useState(0)
  const start = page * pageSize
  const items = rows.slice(start, start + pageSize).map(row => isObject(row) ? row : { value: row })
  const columns = Array.from(new Set(items.flatMap(item => Object.keys(item))))
  return <>
    <div className="scroll grid-wrap" tabIndex={0} key={page}>
      <table>
        <thead><tr><th scope="col">#</th>
          {columns.map(column => <th key={column} scope="col">{column}</th>)}
        </tr></thead>
        <tbody>
          {items.map((row, i) => <tr key={i}>
            <th scope="row">{start + i + 1}</th>
            {columns.map(column => {
              const value = Object.hasOwn(row, column) ? row[column] : undefined
              return <td key={column}>{typeof value === 'string' ? value : JSON.stringify(value)}</td>
            })}
          </tr>)}
        </tbody>
      </table>
      {!items.length && <p className="message">This collection is empty.</p>}
    </div>
    <div className="pagination flex items-center justify-end gap-2">
      <span aria-live="polite">{items.length ? start + 1 : 0}–{start + items.length} of {rows.length.toLocaleString('en-US')} rows</span>
      <button className="icon" aria-label="Previous page" disabled={!page} onClick={() => setPage(page - 1)}><ChevronLeft size={17}/></button>
      <button className="icon" aria-label="Next page" disabled={start + pageSize >= rows.length} onClick={() => setPage(page + 1)}><ChevronRight size={17}/></button>
    </div>
  </>
}

export function DataView({ data }: { data: unknown }) {
  const collections: [string, unknown[]][] = Array.isArray(data) ? [['Rows', data]]
    : isObject(data) ? Object.entries(data).filter((entry): entry is [string, unknown[]] => Array.isArray(entry[1])) : []
  const [index, setIndex] = useState(0)
  const collection = collections[index]
  return <section className="data-view">
    {collections.length > 0 && <div className="collection flex items-center gap-3">
      <label htmlFor="collection">Preview</label>
      <select id="collection" value={index} onChange={event => setIndex(Number(event.target.value))}>
        {collections.map(([name, rows], i) => <option key={i} value={i}>{name} ({rows.length.toLocaleString('en-US')})</option>)}
        <option value={collections.length}>Full JSON</option>
      </select>
    </div>}
    {collection ? <Table key={index} rows={collection[1]} />
      : <Source name="Data" text={JSON.stringify(data, null, 2)}/>}
  </section>
}

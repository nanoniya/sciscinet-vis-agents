import { useEffect, useRef, useState } from 'react'
import {
  Binary, Braces, Check, ChevronDown, ChevronRight, CircleAlert, CircleStop,
  Hash, History, LoaderCircle, PanelLeftClose, Plus, Search, Table2, Text, X,
} from 'lucide-react'
import type { Turn } from './useAnalysis'

import { isObject } from './api'

function Schema({ insert, profile }: Pick<SidebarProps, 'insert' | 'profile'>) {
  const schema: Record<string, string[]> = {}
  const numbers = new Set<string>()
  const records = profile?.tables
  if (isObject(records)) {
    const entries = Object.entries(records).sort(([a], [b]) =>
      Number(b === 'works') - Number(a === 'works') || a.localeCompare(b))
    for (const [key, table] of entries) {
      if (!isObject(table) || !isObject(table.columns)) continue
      schema[key] = Object.keys(table.columns)
      for (const [name, col] of Object.entries(table.columns)) {
        if (isObject(col) && 'min' in col) numbers.add(key + '.' + name)
      }
    }
  }
  const [expanded, setExpanded] = useState(['works'])
  const [filter, setFilter] = useState('')
  const key = filter.trim().toLowerCase()
  const tables = Object.entries(schema).map(([name, fields]) => ({
    name, fields: name.includes(key) ? fields : fields.filter(field => field.includes(key)),
  })).filter(table => table.fields.length)

  return <>
    <div className="search flex items-center gap-2">
      <Search size={16} />
      <input aria-label="Filter schema" placeholder="Find tables or fields" value={filter}
        onChange={event => setFilter(event.target.value)} />
      {filter && <button aria-label="Clear filter" onClick={() => setFilter('')}><X size={15}/></button>}
    </div>
    <div className="schema scroll">
      <p className="eyebrow">Tables <span>{tables.length}</span></p>
      {!tables.length && <p role="status">No matching tables or fields.</p>}
      {tables.map(({ name, fields }) => {
        const shown = key ? true : expanded.includes(name)
        return <div key={name}>
          <button className="table-heading flex items-center gap-2.5" aria-expanded={shown}
            disabled={!!key} onClick={() => setExpanded(shown ? expanded.filter(n => n !== name) : [...expanded, name])}>
            {shown ? <ChevronDown size={14}/> : <ChevronRight size={14}/>}
            <Table2 className="table-icon" size={16} />
            {name}
          </button>
          {shown && <ul className="fields">
            {fields.map(field => {
              const Icon = numbers.has(name + '.' + field) ? Hash : field === 'is_fsu' ? Binary : Text
              const qualified = name + '.' + field
              return <li key={field}>
                <button className="flex items-center gap-2.5" onClick={() => insert(qualified)}
                  title={'Insert ' + qualified} aria-label={'Insert ' + qualified + ' into query'}>
                  <Icon size={14} />{field}<Plus className="add-field ml-auto" size={14}/>
                </button>
              </li>
            })}
          </ul>}
        </div>
      })}
    </div>
  </>
}

const status = {
  complete: [Check, 'Completed'],
  failed: [CircleAlert, 'Failed'],
  stopped: [CircleStop, 'Stopped'],
  working: [LoaderCircle, 'Running'],
  loading: [LoaderCircle, 'Loading'],
} as const

interface SidebarProps {
  profile?: Record<string, unknown>
  history: Turn[]
  active?: Turn
  busy: boolean
  showingHistory: boolean
  setShowingHistory: (show: boolean) => void
  choose: (turn: Turn) => void
  insert: (field: string) => void
  close: () => void
}

export function Sidebar({ profile, history, active, busy, showingHistory, setShowingHistory, choose, insert, close }: SidebarProps) {
  const selected = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (showingHistory) selected.current?.scrollIntoView({ block: 'nearest' })
  }, [active?.index, showingHistory])
  return <>
    <div className="rail-head flex items-center gap-1">
      <button className="rail-tab" aria-pressed={!showingHistory} onClick={() => setShowingHistory(false)}>
        <Braces size={16}/>Schema
      </button>
      <button className="rail-tab" aria-pressed={showingHistory} onClick={() => setShowingHistory(true)}>
        <History size={16}/>History
      </button>
      <button className="icon ml-auto" aria-label="Hide sidebar" title="Hide sidebar" onClick={close}>
        <PanelLeftClose size={17}/>
      </button>
    </div>
    {showingHistory ? <div className="history scroll">
      <p className="eyebrow">This session <span>{history.length}</span></p>
      {!history.length && <p>Your analyses will appear here.</p>}
      <ol>
        {history.map(turn => {
          const isSelected = turn.index === active?.index
          const [Icon, label] = status[turn.status]
          const parent = turn.parent && history.find(item => item.completedId === turn.parent)
          return <li key={turn.index}>
            <button className="history-item" aria-current={isSelected}
              ref={isSelected ? selected : null} disabled={busy && !isSelected}
              onClick={() => !isSelected && choose(turn)}>
              <span className="flex items-center gap-1.5">
                Analysis #{turn.index + 1}{parent && ` · Follow-up to #${parent.index + 1}`}
                <Icon aria-label={label} className={'ml-auto ' + turn.status} size={15}/>
              </span>
              {turn.query}
            </button>
          </li>
        })}
      </ol>
    </div> : <Schema profile={profile} insert={insert}/>}
  </>
}

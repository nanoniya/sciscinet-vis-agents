import { useEffect, useRef, useState, type RefObject } from 'react'
import {
  Activity, ArrowUp, ArrowUpRight, Check, ChevronDown, CircleAlert, CircleStop, CornerDownLeft, Database,
  LoaderCircle, PanelLeftOpen, Pencil, Plus, RefreshCw, Square,
} from 'lucide-react'
import { errorText, getProfile, getExamples, type Example, stages } from './api'
import { Drawer, Profile, Trace } from './Inspect'
import { Sidebar } from './Sidebar'
import { useAnalysis, type Turn } from './useAnalysis'
import { Viewport } from './Viewport'
import { Whale } from './Whale'

function Composer({ input, value, change, submit, stop, busy, follow, home }: {
  input: RefObject<HTMLTextAreaElement | null>
  value: string
  change: (value: string) => void
  submit: () => void
  stop: () => void
  busy: boolean
  follow: boolean
  home: boolean
}) {
  return <form className="composer" onSubmit={event => {
    event.preventDefault()
    if (!busy && value.trim()) submit()
    else input.current?.focus()
  }}>
    <textarea ref={input} value={value} rows={home ? 3 : 2}
      aria-label={follow ? 'Follow-up query' : 'Analysis query'}
      placeholder={follow ? 'Ask a follow-up…' : home ? 'Describe the analysis or visualization you need…' : 'Ask a question…'}
      onChange={event => change(event.target.value)}
      onKeyDown={event => {
        if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
          event.preventDefault()
          if (!busy) event.currentTarget.form?.requestSubmit()
        }
      }}/>
    <div className="flex items-center justify-between gap-2">
      <span className="hint flex items-center gap-1.5">
        <kbd>Shift</kbd><kbd><CornerDownLeft aria-label="Enter" size={12}/></kbd>New line
      </span>
      {busy ? <button key="stop" type="button" className="secondary compact" onClick={stop}>
        <Square size={12} fill="currentColor"/>Stop
      </button> : <button key="send" className="solid" type="submit" aria-disabled={!value.trim()}
        aria-label={follow ? 'Send follow-up' : 'Run analysis'}>
        {home && 'Run analysis'}<ArrowUp size={18}/>
      </button>}
    </div>
  </form>
}

function Progress({ turn, retry, edit, trace }: {
  turn: Turn
  retry: () => void
  edit: () => void
  trace: () => void
}) {
  const [now, setNow] = useState(Date.now)
  const failed = turn.status === 'failed'
  const stopped = turn.status === 'stopped'
  const loading = turn.status === 'loading'
  const running = turn.status === 'working'
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [running])
  const seconds = Math.max(0, Math.floor((now - turn.started) / 1000))
  const last = turn.events.at(-1)
  if (stopped || failed) return <div className="message centered">
    {stopped ? <CircleStop size={26}/> : <CircleAlert size={26} className="error"/>}
    <h2>{stopped ? 'Request stopped' : turn.completedId ? 'Couldn’t load the result' : 'Analysis failed'}</h2>
    <p role="alert">{turn.issue ?? 'Updates stopped. The analysis may still be running on the server.'}</p>
    <div className="flex flex-wrap gap-2">
      <button className="solid" onClick={retry}><RefreshCw size={15}/>{turn.completedId ? 'Reload result' : 'Retry'}</button>
      {!turn.completedId && <button className="secondary" onClick={edit}><Pencil size={15}/>Edit query</button>}
    </div>
  </div>

  const reached = new Set(turn.events.map(event => event.stage))
  return <div className="progress centered">
    <div className="flex items-center justify-between gap-4">
      <h2>{loading ? 'Loading result' : 'Running analysis'}</h2>
      {running && <time>{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}</time>}
    </div>
    <p className="pending-query">{turn.query}</p>
    {running && <ol>
      {(['profiler', 'planner', 'data', 'visualization', 'verification'] as const).map(stage =>
        <li key={stage} className={last?.stage === stage ? 'current' : reached.has(stage) ? 'seen' : ''}>
          {last?.stage === stage ? <LoaderCircle size={17} className="spin"/>
            : reached.has(stage) ? <Check size={17}/> : <span className="pending-dot"/>}
          {stages[stage]}
        </li>)}
    </ol>}
    <p role="status">{loading ? 'Retrieving the completed run…' : last?.message || 'Connecting to the analysis service…'}</p>
    <button className="quiet" onClick={trace}><Activity size={16}/>View agent trace</button>
  </div>
}

function Gallery({ open }: { open: (card: Example) => void }) {
  const [cards, setCards] = useState<Example[]>([])
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const request = new AbortController()
    getExamples(request.signal).then(setCards).catch(() => {
      if (!request.signal.aborted) setFailed(true)
    })
    return () => request.abort()
  }, [])
  if (failed) return <p className="mt-5" role="status">Saved sessions are unavailable.</p>
  if (!cards.length) return null
  return <section className="gallery" aria-labelledby="sessions">
    <div className="gallery-head"><h2 id="sessions">Saved exploratory sessions</h2>
      <span>Open without a model call</span></div>
    <div className="examples">
      {cards.map(card => <button key={card.run_id} type="button" className="example"
          aria-label={'Open ' + card.title} title={card.query} onClick={() => open(card)}>
        {card.preview && <img alt="" src={'/api/examples/' + card.run_id + '/preview'}/>}
        <span><strong>{card.title}</strong>
          <small>{card.parent_id ? 'Follow-up · ' : ''}{card.query}</small></span>
        <ArrowUpRight size={16}/>
      </button>)}
    </div>
  </section>
}

const narrow = window.matchMedia('(max-width: 900px)')

export default function App() {
  const analysis = useAnalysis()
  const { active, history, busy, run } = analysis
  const [draft, setDraft] = useState('')
  const [drawer, setDrawer] = useState<'profile' | 'trace' | 'navigation'>()
  const [collapsed, setCollapsed] = useState(false)
  const [mobile, setMobile] = useState(narrow.matches)
  const [showingHistory, setShowingHistory] = useState(() =>
    new URLSearchParams(window.location.search).has('run'))
  const [runtimeError, setRuntimeError] = useState<string>()
  const [profile, setProfile] = useState<Record<string, unknown>>()
  const [profileError, setProfileError] = useState<string>()
  const [refresh, setRefresh] = useState(0)
  const editor = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    function resize() {
      setMobile(narrow.matches)
      setDrawer(current => current === 'navigation' ? undefined : current)
    }
    narrow.addEventListener('change', resize)
    return () => narrow.removeEventListener('change', resize)
  }, [])

  useEffect(() => {
    const request = new AbortController()
    setProfileError(undefined)
    getProfile(request.signal).then(setProfile).catch(error => {
      if (!request.signal.aborted) setProfileError(errorText(error))
    })
    return () => request.abort()
  }, [refresh])

  function close() { setDrawer(undefined) }

  function focus(position?: number) {
    requestAnimationFrame(() => {
      const field = editor.current
      field?.focus()
      if (field && position !== undefined) field.setSelectionRange(position, position)
    })
  }

  function insert(field: string) {
    const before = draft.slice(0, editor.current?.selectionStart ?? draft.length)
    const after = draft.slice(editor.current?.selectionEnd ?? draft.length)
    const prefix = before + (/\S$/.test(before) ? ' ' : '') + field + ' '
    setDraft(prefix + after)
    close()
    focus(prefix.length)
  }

  function submit(query: string) {
    if (!query.trim() || busy) return
    setRuntimeError(undefined)
    setShowingHistory(true)
    setDraft('')
    analysis.submit(query)
  }

  const sidebar = <Sidebar profile={profile} history={history} active={active} busy={busy}
    showingHistory={showingHistory} setShowingHistory={setShowingHistory}
    close={() => mobile ? close() : setCollapsed(true)} insert={insert}
    choose={turn => {
      close()
      setRuntimeError(undefined)
      void analysis.open(turn)
    }}/>

  const composer = <Composer input={editor} value={draft} change={setDraft} stop={analysis.stop}
    submit={() => submit(draft)} busy={busy} follow={!!(run || active?.parent)} home={!active}/>

  const connection = profile ? 'Dataset profile loaded' : profileError ? 'Dataset profile unavailable' : 'Loading dataset profile'
  return <>
    <header className="masthead flex items-center">
      <div className="brand flex items-center"><img src="/tidal.svg" alt=""/>Tidal</div>
      <span className="rule"/>
      <button className="dataset quiet" aria-haspopup="dialog" title={connection} onClick={() => setDrawer('profile')}>
        <Database size={16}/>OpenAlex
        <span role="img" aria-label={connection} className={'dot ' + (profile ? 'loaded' : profileError ? 'unavailable' : '')}/>
        <ChevronDown size={14}/>
      </button>
      <div className="ml-auto flex items-center gap-3">
        <button className="quiet trace-button" aria-label="Agent trace" title="Agent trace" disabled={!active}
          aria-haspopup="dialog" onClick={() => setDrawer('trace')}>
          <Activity size={17} className={busy ? 'current' : ''}/><span className="wide">Agent trace</span>
        </button>
        <button className="secondary" disabled={busy || (!active && !draft)} aria-label="New analysis" title="New analysis"
          onClick={() => {
            setDraft('')
            analysis.reset()
            setRuntimeError(undefined)
            setShowingHistory(false)
            focus()
          }}>
          <Plus size={17}/><span className="wide">New analysis</span>
        </button>
      </div>
    </header>
    <div className={'workbench ' + (active ? 'has-turn' : 'home')}>
      {!mobile && !collapsed && <aside className="rail" aria-label="Schema and history">
        {sidebar}{active && composer}
      </aside>}
      <main>
        {(mobile || collapsed) && <button className="icon show-sidebar" title="Show sidebar"
          aria-label="Show schema and history" onClick={() => mobile ? setDrawer('navigation') : setCollapsed(false)}>
          <PanelLeftOpen size={18}/>
        </button>}
        {!active ? <section className="start scroll">
          <div className="welcome">
            <Whale/>
            <h1>What would you like to explore?</h1>
            {composer}
            <Gallery open={card => {
              setRuntimeError(undefined)
              setShowingHistory(true)
              setDraft('')
              analysis.loadExample(card.run_id, card.query)
            }}/>
          </div>
        </section> : run ? <Viewport key={run.run_id} run={run} issue={runtimeError} setIssue={setRuntimeError}/>
          : <div className="pending scroll">
            <Progress key={active.index} turn={active} trace={() => setDrawer('trace')}
              retry={() => active.completedId ? void analysis.open(active) : submit(active.query)}
              edit={() => { setDraft(active.query); focus() }}/>
          </div>}
        {active && (mobile || collapsed) && <div className="composer-dock">{composer}</div>}
      </main>
    </div>
    {drawer === 'profile' && <Drawer title="OpenAlex" close={close}>
      <Profile profile={profile} issue={profileError} reload={() => setRefresh(value => value + 1)}/>
    </Drawer>}
    {drawer === 'trace' && active && <Drawer title="Agent trace" close={close}>
      <Trace turn={active} run={run} runtimeError={runtimeError}/>
    </Drawer>}
    {drawer === 'navigation' && <Drawer side="left" title="Schema and history" close={close}>{sidebar}</Drawer>}
  </>
}

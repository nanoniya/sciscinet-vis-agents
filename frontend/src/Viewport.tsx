import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  ChartNoAxesCombined, ChevronDown, Download, Focus, LoaderCircle, Minus, Plus,
  RefreshCw, Table2,
} from 'lucide-react'
import type { Run } from './api'
import { DataView } from './Inspect'

type Command = { type: 'zoom', factor: number } | { type: 'export', format: 'svg' | 'png' }

function Export({ disabled, send }: { disabled: boolean, send: (command: Command) => void }) {
  const [expanded, setExpanded] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!expanded) return
    function dismiss(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setExpanded(false)
    }
    const close = () => setExpanded(false)
    document.addEventListener('pointerdown', dismiss)
    window.addEventListener('blur', close)
    return () => {
      document.removeEventListener('pointerdown', dismiss)
      window.removeEventListener('blur', close)
    }
  }, [expanded])
  return <div className="relative" ref={root}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setExpanded(false) }}
    onKeyDown={event => {
      if (event.key === 'Escape') {
        setExpanded(false)
        toggle.current?.focus()
      }
    }}>
    <button className="solid compact" aria-label="Export visualization" ref={toggle}
      disabled={disabled} aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
      <Download size={15}/><span className="wide">Export</span><ChevronDown size={13}/>
    </button>
    {expanded && <div className="export-options">
      {(['svg', 'png'] as const).map(format => <button key={format} onClick={() => {
        setExpanded(false)
        toggle.current?.focus()
        send({ type: 'export', format })
      }}>Download {format.toUpperCase()}</button>)}
    </div>}
  </div>
}

interface ViewportProps {
  run: Run
  issue?: string
  setIssue: (message?: string) => void
}

export function Viewport({ run, issue, setIssue }: ViewportProps) {
  const [preview, setPreview] = useState(false)
  const [ready, setReady] = useState(false)
  const frame = useRef<HTMLIFrameElement>(null)
  const sent = useRef<HTMLIFrameElement | null>(null)

  function renderInto(node: HTMLIFrameElement) {
    // Never replay a data bundle if generated content navigates its own frame.
    if (sent.current === node) {
      setReady(false)
      setIssue('The visualization left the rendering page.')
      return
    }
    sent.current = node
    node.contentWindow?.postMessage({ type: 'render', javascript: run.javascript, data: run.data }, '*')
  }

  // The sandbox has an opaque origin. Bind replies to this frame, never to other windows.
  useLayoutEffect(() => {
    function receive(event: MessageEvent) {
      if (!frame.current || sent.current !== frame.current || event.source !== frame.current.contentWindow || event.origin !== 'null') return
      if (event.data?.type === 'ready') {
        setReady(true)
        setIssue()
      } else if (event.data?.type === 'error') {
        setReady(false)
        setIssue(typeof event.data.message === 'string' && event.data.message
          ? event.data.message : 'Rendering failed.')
      }
    }
    window.addEventListener('message', receive)
    return () => window.removeEventListener('message', receive)
  }, [setIssue])

  useEffect(() => {
    if (ready || issue) return
    const timer = window.setTimeout(() => setIssue('The rendering frame did not respond.'), 30000)
    return () => clearTimeout(timer)
  }, [ready, issue, setIssue])

  function send(command: Command) {
    if (ready) frame.current?.contentWindow?.postMessage(command, '*')
  }

  return <div className="viewport">
    <div className="view-bar flex items-center justify-between">
      <div className="tabs flex" role="group" aria-label="Result view">
        <button aria-label="Visualization" aria-pressed={!preview} onClick={() => setPreview(false)}>
          <ChartNoAxesCombined size={16}/><span className="wide">Visualization</span>
        </button>
        <button aria-label="Data" aria-pressed={preview} onClick={() => setPreview(true)}>
          <Table2 size={16}/><span className="wide">Data</span>
        </button>
      </div>
      {!preview && <div className="flex items-center">
        <div className="zoom flex">
          {([[-1, 'Zoom out', Minus], [0, 'Reset view', Focus], [1, 'Zoom in', Plus]] as const)
            .map(([step, label, Icon]) => <button key={label} disabled={!ready} aria-label={label}
              title={label} className="icon" onClick={() => send({ type: 'zoom', factor: step ? 1.2 ** step : 0 })}>
              <Icon size={16}/>
            </button>)}
        </div>
        <Export disabled={!ready} send={send}/>
      </div>}
    </div>
    <div className="result relative flex-1">
      {!issue && <iframe ref={frame} title="Interactive visualization"
        sandbox="allow-scripts allow-downloads" src="/api/runtime"
        style={{ visibility: preview ? 'hidden' : 'visible' }}
        onLoad={event => renderInto(event.currentTarget)}/> }
      {preview ? <DataView data={run.data}/> : issue ? <div className="message centered">
        <h2>Unable to render</h2>
        <p role="alert">{issue}</p>
        <button className="secondary" onClick={() => setIssue()}>
          <RefreshCw size={15}/>Reload visualization
        </button>
      </div> : !ready && <div className="centered flex gap-2 items-center" role="status">
        <LoaderCircle className="spin" size={18}/>Loading visualization…
      </div>}
    </div>
  </div>
}

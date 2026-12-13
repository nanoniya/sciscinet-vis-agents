import { test } from 'node:test'
import assert from 'node:assert/strict'
import { getRun, queryRun, readTrace, getProfile } from '../src/api.ts'

const event = (stage, message, run_id = 'unit') => ({ stage, message, run_id })
const record = data => 'data: ' + JSON.stringify(data) + '\r\n\r\n'
const done = event('done', 'Complete')

function stream(text) {
  const bytes = new TextEncoder().encode(text)
  return new ReadableStream({
    start(controller) {
      for (const byte of bytes) controller.enqueue(Uint8Array.of(byte))
      controller.close()
    },
  })
}

test('reads split UTF-8, comments, optional details and terminal events', async () => {
  const progress = { ...event('visualization', 'Iteration β'), detail: 'a\nb' }
  const events = []
  const id = await readTrace(stream(': heartbeat\n\n' + record(progress) + record(done)), item => events.push(item))
  assert.equal(id, 'unit')
  assert.deepEqual(events, [progress, done])
})

test('rejects interrupted and malformed streams or mixed run identifiers', async () => {
  const progress = record(event('data', 'Working'))
  await assert.rejects(readTrace(stream(progress), () => {}), /closed/)
  await assert.rejects(readTrace(stream('data: {}\n\n'), () => {}), /Invalid analysis event/)
  await assert.rejects(readTrace(stream(progress + record(event('done', 'Complete', 'other'))), () => {}), /Invalid analysis event/)
})

test('server errors appear in trace before rejection', async () => {
  const failure = event('error', 'Analysis stopped')
  const events = []
  await assert.rejects(readTrace(stream(record(failure)), item => events.push(item)), /Analysis stopped/)
  assert.deepEqual(events, [failure])
})

test('posts parent_id only for follow-ups and forwards the abort signal', async t => {
  const { signal } = new AbortController()
  const requests = []
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    assert.equal(url, '/api/query')
    assert.equal(init.method, 'POST')
    assert.equal(init.signal, signal)
    requests.push(JSON.parse(init.body))
    return new Response(record(done))
  })
  await queryRun('first', undefined, signal, () => {})
  await queryRun('next', 'unit', signal, () => {})
  assert.deepEqual(requests, [{ query: 'first' }, { query: 'next', parent_id: 'unit' }])
})

test('loads the matching artifact and rejects incomplete responses', async t => {
  const run = {
    run_id: 'unit', query: 'test', plan: {}, profile: {}, data: [],
    trace: [done], python: '', javascript: '',
  }
  const { signal } = new AbortController()
  const fetchMock = t.mock.method(globalThis, 'fetch', async url => {
    assert.equal(url, '/api/runs/unit')
    return Response.json(run)
  })
  assert.deepEqual(await getRun('unit', signal), run)
  fetchMock.mock.mockImplementation(async () => Response.json({ ...run, trace: null }))
  await assert.rejects(getRun('unit', signal), /incomplete run/)
  await assert.rejects(getRun('..', signal), /Invalid run identifier/)
})

test('reports service error details, with an HTTP fallback for empty proxy responses', async t => {
  const { signal } = new AbortController()
  const fetchMock = t.mock.method(globalThis, 'fetch', async url => {
    assert.equal(url, '/api/profile')
    return Response.json({ detail: 'Dataset unavailable' }, { status: 503 })
  })
  await assert.rejects(getProfile(signal), /Dataset unavailable/)
  fetchMock.mock.mockImplementation(async () => new Response('', { status: 502 }))
  await assert.rejects(getProfile(signal), /HTTP 502/)
})

import { ancestors, getExamples } from '../src/api.ts'

test('restores missing turns oldest first without storing parent data twice', async t => {
  const [a,b,c] = ['a','b','c'].map(letter => letter.repeat(32))
  const rows = [a,b,c].map((id,i) => ({
    run_id: id, parent_id: i === 0 ? null : i === 1 ? a : b, query: String(i),
    trace: [done], plan: {}, profile: {}, data: [], python: '', javascript: '',
  }))
  const { signal } = new AbortController()
  t.mock.method(globalThis, 'fetch', async url => Response.json(rows.find(r => url.endsWith(r.run_id))))
  const history = await ancestors(rows[2], new Set(), signal)
  assert.deepEqual(history.map(h => h.run_id), [a,b])
  assert.equal('data' in history[0], false)
  assert.equal((await ancestors(rows[2], new Set([b]), signal)).length, 0)
  rows[0].parent_id = c
  await assert.rejects(ancestors(rows[2], new Set(), signal), /Invalid analysis history/)
})

test('rejects invalid example ids before opening a saved session', async t => {
  t.mock.method(globalThis, 'fetch', async () => Response.json([{run_id:'bad'}]))
  await assert.rejects(getExamples(new AbortController().signal), /Invalid example/)
})

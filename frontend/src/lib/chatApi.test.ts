import { describe, expect, it } from 'vitest'
import { ChatApiError, sendChatMessage, type ChatReply } from './chatApi'

const REPLY: ChatReply = {
  sessionId: '0b9f4c1e-6f1a-4a43-9d5e-1f8a2b3c4d5e',
  reply: 'Happy to help. Could I have your full name, please?',
  understood: { intent: 'status', label: 'Application status', ref: null, urgent: false, frustrated: false },
  memory: { name: null, ref: null, pending: 'status', offeredSlots: [] },
  chips: [],
  actions: [],
  meta: { source: 'nova', understoodBy: 'nova', modelId: 'amazon.nova-pro-v1:0', fallback: false, latencyMs: 700, newSession: true },
}

function fakeFetch(status: number, body: unknown) {
  const calls: { url: string; init: RequestInit }[] = []
  const fetchFn = async (url: string, init: RequestInit) => {
    calls.push({ url, init })
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  }
  return { fetchFn, calls }
}

describe('sendChatMessage', () => {
  it('posts the message with the session and a message id, and returns the reply', async () => {
    const { fetchFn, calls } = fakeFetch(200, REPLY)

    const reply = await sendChatMessage(fetchFn, { sessionId: undefined, message: 'Where is my visa?', clientMessageId: 'm-1' })

    expect(reply).toEqual(REPLY)
    expect(calls[0].url).toBe('/api/chat')
    expect(calls[0].init.method).toBe('POST')
    expect(JSON.parse(String(calls[0].init.body))).toEqual({ sessionId: null, message: 'Where is my visa?', clientMessageId: 'm-1' })
  })

  it('reports too many messages as rate limited', async () => {
    const { fetchFn } = fakeFetch(429, { detail: 'Too many messages' })

    await expect(sendChatMessage(fetchFn, { message: 'hi', clientMessageId: 'm-2' })).rejects.toMatchObject({ kind: 'rate-limited' })
  })

  it('reports server errors and a broken network as unavailable', async () => {
    const { fetchFn } = fakeFetch(502, {})
    const offline = async () => {
      throw new TypeError('Failed to fetch')
    }

    await expect(sendChatMessage(fetchFn, { message: 'hi', clientMessageId: 'm-3' })).rejects.toMatchObject({ kind: 'unavailable' })
    await expect(sendChatMessage(offline, { message: 'hi', clientMessageId: 'm-4' })).rejects.toBeInstanceOf(ChatApiError)
  })

  it('rejects a reply that does not have the expected shape', async () => {
    const { fetchFn } = fakeFetch(200, { reply: 42 })

    await expect(sendChatMessage(fetchFn, { message: 'hi', clientMessageId: 'm-5' })).rejects.toMatchObject({ kind: 'unavailable' })
  })
})

it('retries a transient failure once with exactly the same session and message id', async () => {
  const { sendChatMessageWithRetry } = await import('./chatApi')
  const bodies: string[] = []
  const fetchFn = async (_url: string, init: RequestInit) => {
    bodies.push(String(init.body))
    if (bodies.length === 1) throw new TypeError('network unavailable')
    return new Response(JSON.stringify(REPLY))
  }
  const result = await sendChatMessageWithRetry(fetchFn, { sessionId: 'session', message: 'status', clientMessageId: 'stable' })
  expect(result).toEqual(REPLY)
  expect(bodies).toHaveLength(2)
  expect(bodies[0]).toBe(bodies[1])
})

it('does not retry rate limits or a first turn whose new session might have been lost', async () => {
  const { sendChatMessageWithRetry } = await import('./chatApi')
  const limited = fakeFetch(429, {})
  await expect(sendChatMessageWithRetry(limited.fetchFn, { sessionId: 'session', message: 'hi', clientMessageId: 'm' })).rejects.toMatchObject({ kind: 'rate-limited' })
  expect(limited.calls).toHaveLength(1)
  const first = fakeFetch(502, {})
  await expect(sendChatMessageWithRetry(first.fetchFn, { message: 'hi', clientMessageId: 'm' })).rejects.toMatchObject({ kind: 'unavailable' })
  expect(first.calls).toHaveLength(1)
})

it('stops after one failed retry', async () => {
  const { sendChatMessageWithRetry } = await import('./chatApi')
  const failed = fakeFetch(502, {})
  await expect(sendChatMessageWithRetry(failed.fetchFn, { sessionId: 'session', message: 'hi', clientMessageId: 'm' })).rejects.toMatchObject({ kind: 'unavailable' })
  expect(failed.calls).toHaveLength(2)
})

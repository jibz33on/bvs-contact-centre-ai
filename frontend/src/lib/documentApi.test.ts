import { describe, expect, it } from 'vitest'
import { DOCUMENTS_ENDPOINT, DocumentUploadError, sendDocuments } from './documentApi'

const REPLY = {
  sessionId: 's-1',
  reply: "Thanks, Omar. I've received your passport (1 file) and saved it securely.",
  understood: null,
  memory: { name: 'Omar Haddad', ref: 'BVS-10102', pending: null, offeredSlots: [] },
  chips: [],
  actions: [],
  meta: { source: 'template', understoodBy: 'rules', modelId: null, fallback: false, latencyMs: 0, newSession: false },
}

function fakeFetch(status: number, body: unknown) {
  const calls: { url: string; init: RequestInit }[] = []
  const fetchFn = async (url: string, init: RequestInit) => {
    calls.push({ url, init })
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  }
  return { fetchFn, calls }
}

const photo = () => new File([new Uint8Array([0xff, 0xd8, 0xff])], 'front.jpg', { type: 'image/jpeg' })

describe('sendDocuments', () => {
  it('posts the chat session and every file as one form', async () => {
    const { fetchFn, calls } = fakeFetch(200, REPLY)

    const reply = await sendDocuments(fetchFn, 's-1', [photo(), photo()])

    expect(reply.reply).toContain('received your passport')
    expect(calls[0].url).toBe(DOCUMENTS_ENDPOINT)
    const form = calls[0].init.body as FormData
    expect(form.get('sessionId')).toBe('s-1')
    expect(form.getAll('files')).toHaveLength(2)
  })

  it.each([
    [409, 'no-offer'],
    [413, 'too-large'],
    [429, 'rate-limited'],
    [503, 'unavailable'],
    [500, 'unavailable'],
  ])('turns status %i into a %s failure', async (status, kind) => {
    const { fetchFn } = fakeFetch(status, { detail: {} })

    await expect(sendDocuments(fetchFn, 's-1', [photo()])).rejects.toMatchObject({ kind })
  })

  it('treats an unexpected reply shape as unavailable', async () => {
    const { fetchFn } = fakeFetch(200, { reply: 42 })

    const error = await sendDocuments(fetchFn, 's-1', [photo()]).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(DocumentUploadError)
  })
})

import { afterEach, describe, expect, it, vi } from 'vitest'
import { createInitialState } from '../store/caseReducer'
import { loadSharedTickets, saveTicketAction } from './ticketApi'

afterEach(() => vi.unstubAllGlobals())

describe('shared ticket API', () => {
  it('loads shared records without a browser-generated number', async () => {
    const ticket = { ...createInitialState().tickets[0], id: '9001', persistent: true, revision: '2026-12-05T10:00:00+00:00' }
    const request = vi.fn().mockResolvedValue(new Response(JSON.stringify([ticket])))
    vi.stubGlobal('fetch', request)
    expect(await loadSharedTickets()).toEqual([ticket])
    expect(request).toHaveBeenCalledWith('/api/tickets', { cache: 'no-store' })
  })

  it('saves staff changes to the existing number and returns the server record', async () => {
    const ticket = { ...createInitialState().tickets[0], id: '9001', persistent: true, revision: '2026-12-05T10:00:00+00:00', team: 'Finance' }
    const request = vi.fn().mockResolvedValue(new Response(JSON.stringify(ticket)))
    vi.stubGlobal('fetch', request)
    expect(await saveTicketAction('9001', { team: 'Finance' })).toEqual(ticket)
    expect(request).toHaveBeenCalledWith('/api/tickets/9001', expect.objectContaining({ method: 'PATCH', body: '{"team":"Finance"}' }))
  })

  it('reports a failed save instead of treating it as successful', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })))
    await expect(saveTicketAction('9001', { status: 'Resolved' })).rejects.toThrow('could not be saved')
    await expect(loadSharedTickets()).rejects.toThrow('unavailable')
  })
})


it('rejects malformed successful responses before they reach the store', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify([{ id: '9001' }]))))
  await expect(loadSharedTickets()).rejects.toThrow('Unexpected shared ticket response')
})

it('keeps simulated ticket numbers separate from database numbers', async () => {
  const { nextTicketId } = await import('./chatTickets')
  const initial = createInitialState()
  expect(nextTicketId([...initial.tickets, { ...initial.tickets[0], id: '9001', persistent: true }])).toBe('demo-1042')
})

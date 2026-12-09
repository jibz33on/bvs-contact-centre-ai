import { afterEach, describe, expect, it, vi } from 'vitest'
import { sampleDashboard } from '../testing/sampleDashboard'
import { loadStaffDashboard, loadStaffDocuments } from './staffApi'

const reply = (body: unknown, ok = true) => vi.fn().mockResolvedValue({ ok, json: async () => body })

const UPLOAD = {
  id: 'u1',
  document: 'Passport',
  customer: 'Maria Santos',
  ref: 'BVS-10177',
  walkIn: false,
  files: 1,
  images: ['/api/staff/documents/u1/files/0'],
  receivedAt: '2026-12-05T08:00:00+00:00',
  status: 'problem',
  statusLabel: 'Needs a person',
  needsPerson: true,
  reason: 'Name differs from the case',
  nextStep: 'Check the passport against the application',
  read: {
    fullName: 'AISHA KHAN',
    passportNumber: 'P12345678',
    nationality: 'Utopian',
    dateOfBirth: '1990-01-02',
    expiryDate: '2031-03-04',
  },
  evidence: { mrz: 'passed', fields: { full_name: 'differ' }, confidence: { full_name: 'high' } },
  checkId: 'u1',
  checkedBy: 'amazon.nova-pro-v1:0',
  ticket: '1052',
}

afterEach(() => vi.unstubAllGlobals())

describe('staff API', () => {
  it('loads the uploads without caching', async () => {
    const fetchMock = reply([UPLOAD])
    vi.stubGlobal('fetch', fetchMock)
    expect(await loadStaffDocuments()).toEqual([UPLOAD])
    expect(fetchMock).toHaveBeenCalledWith('/api/staff/documents', { cache: 'no-store' })
  })

  it('rejects an unexpected documents response', async () => {
    vi.stubGlobal('fetch', reply([{ id: 'u1' }]))
    await expect(loadStaffDocuments()).rejects.toThrow('Unexpected documents response')
  })

  it('asks for the chosen period and checks the shape', async () => {
    const fetchMock = reply(sampleDashboard(30))
    vi.stubGlobal('fetch', fetchMock)
    expect((await loadStaffDashboard(30)).days).toBe(30)
    expect(fetchMock).toHaveBeenCalledWith('/api/staff/dashboard?days=30', { cache: 'no-store' })
  })

  it('reports an unavailable server in plain words', async () => {
    vi.stubGlobal('fetch', reply({}, false))
    await expect(loadStaffDashboard(7)).rejects.toThrow('Dashboard numbers are temporarily unavailable')
  })
})

// The staff read APIs: every upload with its check, and the dashboard numbers.
// Both come from the database, so every computer shows the same thing.

export interface PassportReading {
  fullName: string | null
  passportNumber: string | null // masked by the server, e.g. P1•••78
  nationality: string | null
  expiryDate: string | null
}

export type UploadStatus = 'good' | 'problem' | 'expired' | 'unreadable' | 'received' | 'incomplete'

export interface StaffDocument {
  id: string
  document: string
  customer: string | null
  ref: string | null
  files: number
  receivedAt: string
  status: UploadStatus
  statusLabel: string
  needsPerson: boolean
  reason: string
  nextStep: string
  read: PassportReading | null
  checkId: string | null
  checkedBy: string | null
  ticket: string | null
}

export interface NamedCount {
  name: string
  count: number
}

export interface StaffDashboard {
  days: 7 | 30
  from: string
  to: string
  daily: Array<{ date: string; chat: number; resolvedByAi: number; escalated: number }>
  totals: { requests: number; resolvedByAi: number; escalated: number }
  channels: Record<'chat' | 'phone' | 'email', { connected: boolean; requests: number | null }>
  categories: NamedCount[]
  topics: NamedCount[]
  rejections: { reasons: string[]; daily: Array<{ date: string; counts: Record<string, number> }> }
  firstReplyMs: number | null
}

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null

function isStaffDocument(value: unknown): value is StaffDocument {
  return (
    isObject(value) &&
    typeof value.id === 'string' &&
    typeof value.document === 'string' &&
    typeof value.receivedAt === 'string' &&
    typeof value.status === 'string' &&
    typeof value.statusLabel === 'string' &&
    typeof value.needsPerson === 'boolean' &&
    typeof value.reason === 'string' &&
    typeof value.nextStep === 'string' &&
    (value.read === null || isObject(value.read)) &&
    (value.ticket === null || typeof value.ticket === 'string')
  )
}

function isStaffDashboard(value: unknown): value is StaffDashboard {
  return (
    isObject(value) &&
    (value.days === 7 || value.days === 30) &&
    Array.isArray(value.daily) &&
    isObject(value.totals) &&
    isObject(value.channels) &&
    Array.isArray(value.categories) &&
    Array.isArray(value.topics) &&
    isObject(value.rejections) &&
    Array.isArray(value.rejections.reasons) &&
    Array.isArray(value.rejections.daily) &&
    (value.firstReplyMs === null || typeof value.firstReplyMs === 'number')
  )
}

async function getJson(url: string, what: string): Promise<unknown> {
  const response = await fetch(url, { cache: 'no-store' })
  if (!response.ok) throw new Error(`${what} are temporarily unavailable`)
  return response.json()
}

export async function loadStaffDocuments(): Promise<StaffDocument[]> {
  const data = await getJson('/api/staff/documents', 'Documents')
  if (!Array.isArray(data) || !data.every(isStaffDocument)) throw new Error('Unexpected documents response')
  return data
}

export async function loadStaffDashboard(days: 7 | 30): Promise<StaffDashboard> {
  const data = await getJson(`/api/staff/dashboard?days=${days}`, 'Dashboard numbers')
  if (!isStaffDashboard(data)) throw new Error('Unexpected dashboard response')
  return data
}

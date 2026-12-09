// Talks to the chat backend (POST /api/chat). The server keeps everything the assistant
// remembers; the browser only sends the new message and the session it belongs to.
// Shapes mirror backend/app/chat/schemas.py (camelCase JSON).
import type { Priority, Team } from '../store/types'

export const CHAT_ENDPOINT = '/api/chat'

export interface ChatRequestBody {
  sessionId?: string
  message: string
  /** The same id on a retry returns the same reply instead of a new turn. */
  clientMessageId: string
}

export type EscalationReason =
  | 'complaint'
  | 'urgent-travel'
  | 'human'
  | 'unsupported-language'
  | 'not-understood'
  | 'new-enquiry'
  | 'case-lookup'
  | 'upload-failed'
  | 'document-check'

/** The documents the chat can ask a customer to upload. */
export type DocumentKind = 'passport' | 'visa-copy' | 'emirates-id'

export type BackendAction =
  | {
      type: 'escalate'
      ticketNumber?: string | null
      createdAt?: string | null
      dueAt?: string | null
      reason: EscalationReason
      category: string
      priority: Priority
      team: Team
      rule: string
      why: string
      nextAction: string
      /** Only for an enquiry without a reference: how the Front desk can reach the customer. */
      contactEmail?: string | null
    }
  | { type: 'appointmentBooked'; ref: string; slot: string }
  | { type: 'requestUpload'; ref: string; document: DocumentKind; page?: 'back' | null }
  /** The customer gave an email after a ticket was opened: put it on that ticket. */
  | { type: 'contactEmail'; email: string }

export interface ChatReply {
  sessionId: string
  reply: string
  understood: { intent: string; label: string; ref: string | null; urgent: boolean; frustrated: boolean } | null
  memory: { name: string | null; ref: string | null; pending: string | null; offeredSlots: string[] }
  chips: { label: string; say: string }[]
  actions: BackendAction[]
  meta: {
    source: 'nova' | 'template'
    understoodBy: 'nova' | 'rules'
    modelId: string | null
    fallback: boolean
    latencyMs: number
    newSession: boolean
  }
  /** Only on upload replies: the saved upload, so the chat can point staff to it. */
  documentId?: string | null
}

export type ChatFailure = 'rate-limited' | 'unavailable'

export class ChatApiError extends Error {
  readonly kind: ChatFailure

  constructor(kind: ChatFailure, message: string) {
    super(message)
    this.name = 'ChatApiError'
    this.kind = kind
  }
}

export type FetchFn = (url: string, init: RequestInit) => Promise<Response>

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null

/** A light shape check at the boundary: enough to render safely, not a full schema. */
export function looksLikeReply(value: unknown): value is ChatReply {
  if (!isObject(value) || !isObject(value.memory) || !isObject(value.meta)) return false
  return (
    typeof value.sessionId === 'string' &&
    typeof value.reply === 'string' &&
    Array.isArray(value.chips) &&
    Array.isArray(value.actions) &&
    Array.isArray(value.memory.offeredSlots)
  )
}

export async function sendChatMessage(fetchFn: FetchFn, body: ChatRequestBody): Promise<ChatReply> {
  let response: Response
  try {
    response = await fetchFn(CHAT_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sessionId: body.sessionId ?? null, message: body.message, clientMessageId: body.clientMessageId }),
    })
  } catch (error) {
    throw new ChatApiError('unavailable', `Chat request failed: ${String(error)}`)
  }
  if (response.status === 429) throw new ChatApiError('rate-limited', 'Too many chat messages')
  if (!response.ok) throw new ChatApiError('unavailable', `Chat request failed with status ${response.status}`)
  const data: unknown = await response.json().catch(() => null)
  if (!looksLikeReply(data)) throw new ChatApiError('unavailable', 'Chat reply had an unexpected shape')
  return data
}

/** Retry an established session once; the backend deduplicates its message id.
 * A first-turn response can lose its new session id, so retrying it isn't safe yet. */
export async function sendChatMessageWithRetry(fetchFn: FetchFn, body: ChatRequestBody): Promise<ChatReply> {
  try {
    return await sendChatMessage(fetchFn, body)
  } catch (error) {
    if (!body.sessionId || !(error instanceof ChatApiError) || error.kind !== 'unavailable') throw error
    await new Promise(resolve => setTimeout(resolve, 300))
    return sendChatMessage(fetchFn, body)
  }
}

// Sends files from the chat's upload button (POST /api/documents). The server checks the
// files and answers like a chat turn, so the reply renders exactly like any other.
import { looksLikeReply, type ChatReply, type FetchFn } from './chatApi'

export const DOCUMENTS_ENDPOINT = '/api/documents'

/** no-offer: the chat isn't expecting a file right now (the receptionist rule). */
export type DocumentFailure = 'no-offer' | 'too-large' | 'rate-limited' | 'unavailable'

export class DocumentUploadError extends Error {
  readonly kind: DocumentFailure

  constructor(kind: DocumentFailure, message: string) {
    super(message)
    this.name = 'DocumentUploadError'
    this.kind = kind
  }
}

const FAILURES: Record<number, DocumentFailure> = { 409: 'no-offer', 413: 'too-large', 429: 'rate-limited' }

export async function sendDocuments(fetchFn: FetchFn, sessionId: string, files: readonly File[]): Promise<ChatReply> {
  const form = new FormData()
  form.append('sessionId', sessionId)
  files.forEach((file) => form.append('files', file, file.name))
  let response: Response
  try {
    // No Content-Type header: the browser adds the multipart boundary itself.
    response = await fetchFn(DOCUMENTS_ENDPOINT, { method: 'POST', body: form })
  } catch (error) {
    throw new DocumentUploadError('unavailable', `Upload failed: ${String(error)}`)
  }
  if (!response.ok) {
    throw new DocumentUploadError(FAILURES[response.status] ?? 'unavailable', `Upload failed with status ${response.status}`)
  }
  const data: unknown = await response.json().catch(() => null)
  if (!looksLikeReply(data)) throw new DocumentUploadError('unavailable', 'Upload reply had an unexpected shape')
  return data
}

/** What the chat says when the upload never reached the assistant. */
export const UPLOAD_FAILURE_TEXT: Record<DocumentFailure, string> = {
  'no-offer': "I wasn't expecting a file just then. Tell me which document you'd like to send, and I'll show you where to upload it.",
  'too-large': 'Those files are too big. Please send up to 4 files, each under 10 MB.',
  'rate-limited': 'Too many tries in a short time. Please wait a moment and try again.',
  unavailable: "Sorry, I couldn't receive that just now. Please try again in a moment.",
}

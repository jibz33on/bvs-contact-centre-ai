// Shapes shared by the whole app. The fixtures in src/data use them today;
// the real API will return the same shapes later.

export type Priority = 'High' | 'Medium' | 'Low'
export type Channel = 'Chat' | 'Phone' | 'Email' | 'Web upload'
export type TicketStatus = 'Open' | 'Waiting on customer' | 'Resolved by AI' | 'Resolved'
export type Escalation = 'raised' | 'supervisor'
/** Tickets go to one of three teams; anything that is not visas or money starts at the Front desk. */
export type Team = 'Visa team' | 'Front desk' | 'Finance'

/** A customer's application with the organisation (looked up by reference). */
export interface Application {
  ref: string
  name: string
  service: string
  status: string
  /** Index into APPLICATION_STEPS. */
  step: number
  /** What the application is waiting for. null once it has been received. */
  blocker?: string | null
  email: string
  phone: string
  appointment?: string
  travelDate?: string
  daysOpen?: number
  previousContacts: number
}

export interface Message {
  from: 'customer' | 'ai' | 'agent'
  text: string
}

export interface TimelineEntry {
  text: string
  at: string
}

export interface Ticket {
  id: string
  persistent?: boolean
  revision?: string
  createdAt?: string
  simulated?: boolean
  subject: string
  customer: string
  /** The application reference, when the customer gave one. */
  ref?: string
  channel: Channel
  category: string
  priority: Priority
  team: Team
  status: TicketStatus
  /** When staff must act by (ISO time), or null when the clock is stopped (waiting or closed). */
  dueAt: string | null
  /** Set when the overdue rule raised the priority, or sent a High ticket to the supervisor. */
  escalation?: Escalation
  nextAction: string
  /** How sure the AI was about the category, 0..1, or null when it was a fallback. */
  confidence: number | null
  /** Why the AI classified and routed it this way. */
  reason: string
  /** The automation rule that fired. */
  rule: string
  conversation: Message[]
  timeline: TimelineEntry[]
  /** Suggested reply content, one sentence per item. Staff pick the tone. */
  replyBody?: string[]
  /** An email the customer shared in the chat when they had no reference. */
  contactEmail?: string
}

export type DocumentType = 'Passport' | 'Visa copy' | 'Emirates ID'

export type FieldKey = 'name' | 'documentNumber' | 'passportNumber' | 'nationality' | 'dateOfBirth' | 'expiry' | 'visaType'

/** One value read from a document. value is null when it could not be read. */
export interface ExtractedField {
  value: string | null
  confidence: number
}

/** What OCR returns for one document. Dates are ISO (YYYY-MM-DD). */
export interface ExtractedDocument {
  type: DocumentType
  typeConfidence: number
  fields: Partial<Record<FieldKey, ExtractedField>>
  /** The two machine-readable lines at the bottom of a passport. */
  mrz?: [string, string]
}

export type DocumentDecision = 'approved' | 'replacement-requested'

/** A document a customer sent. The scan itself comes from the sample fixtures. */
export interface StoredDocument {
  id: string
  sampleId: string
  customer: string
  ref?: string
  fileName: string
  receivedAt: string
  source: 'Chat' | 'Web upload'
  ticketId?: string
  decision?: DocumentDecision
}

/** Something the automation did, shown as live activity and the "new" badge. */
export interface ActivityEvent {
  id: string
  text: string
  at: string
  link?: string
}

/** A suggested answer the customer can tap. It either sends text or opens a page. */
export interface Chip {
  label: string
  say?: string
  to?: string
  /** Sample document ids to upload when tapped (demo backup). */
  upload?: string[]
  /** Opens the file picker to send this document to the backend. */
  uploadDocument?: 'passport' | 'visa-copy' | 'emirates-id'
}

export interface ChatMessage {
  id: string
  from: 'customer' | 'ai' | 'agent' | 'system'
  text: string
  at: string
  /** For a customer message: what the AI understood, shown under it. */
  understood?: string
  /** For an agent message: who wrote it. */
  author?: string
}

/** What the assistant remembers between messages in one chat. */
export interface ChatMemory {
  name?: string
  ref?: string
  /** An intent waiting for details, e.g. a status check that needs a reference. */
  pending?: string
  misunderstood: number
  ticketId?: string
  offeredSlots?: string[]
  /** The backend chat session this conversation belongs to. */
  sessionId?: string
}

export interface ChatState {
  messages: ChatMessage[]
  chips: Chip[]
  memory: ChatMemory
  /** Staff replies the customer has not opened the chat to read yet. */
  unreadReplies: number
}

/** How far the sample phone call got, and the ticket it created. */
export interface CallState {
  /** How many lines of the script have been heard. */
  step: number
  ticketId?: string
}

export interface CaseState {
  version: number
  tickets: Ticket[]
  /** Changes the demo made to applications, e.g. a moved appointment. */
  applicationChanges: Record<string, Partial<Application>>
  chat: ChatState
  documents: StoredDocument[]
  call: CallState
  events: ActivityEvent[]
  /** How many events staff have already seen (drives the "N new" badge). */
  seenEvents: number
  /** Uploads from the chat staff haven't opened Documents to see yet (optional: older saved state lacks it). */
  newDocuments?: string[]
  /** The upload the "Passport uploaded" pop-up is showing, if any. */
  uploadNotice?: string
}

export type CaseAction =
  /** now (ISO) restarts the sample deadlines from that time. */
  | { type: 'reset' }
  /** Escalate every open ticket that is past its deadline at this time (ISO). */
  | { type: 'overdueChecked'; now: string }
  /** Demo only: act as if this many hours have passed, then check for overdue tickets. */
  | { type: 'timeSkipped'; hours: number; now: string }
  | { type: 'eventLogged'; event: ActivityEvent }
  | { type: 'eventsSeen' }
  | { type: 'documentUploaded'; id: string }
  | { type: 'uploadNoticeClosed' }
  | { type: 'documentsSeen' }
  | { type: 'ticketCreated'; ticket: Ticket }
  | { type: 'sharedTicketsLoaded'; tickets: Ticket[] }
  | { type: 'ticketUpdated'; id: string; changes: Partial<Omit<Ticket, 'id'>> }
  | { type: 'ticketReassigned'; id: string; team: Team; at: string }
  | { type: 'ticketResolved'; id: string; at: string; messageId: string }
  | { type: 'replySent'; id: string; text: string; at: string; messageId: string }
  | { type: 'applicationUpdated'; ref: string; changes: Partial<Application> }
  | { type: 'chatTurn'; customer: ChatMessage; reply: ChatMessage; chips: Chip[]; memory: ChatMemory }
  | { type: 'chatOpened' }
  | { type: 'chatUpload'; customer: ChatMessage; reply: ChatMessage; chips: Chip[]; memory: ChatMemory }
  | { type: 'documentsReceived'; documents: StoredDocument[] }
  | { type: 'callAdvanced'; step: number }
  | { type: 'callFinished'; ticketId: string }
  | { type: 'callRestarted' }
  | { type: 'documentDecided'; id: string; decision: DocumentDecision; at: string; messageId: string; chatNote?: string }

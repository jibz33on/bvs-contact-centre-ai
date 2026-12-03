// Reads one customer message: what they want, who they are, how they feel.
// Rule-based for the demo; the backend will replace this with a Bedrock model
// that returns the same Understanding shape.
import { matchFaq } from './faq'

export type Intent =
  | 'greeting'
  | 'status'
  | 'missing-documents'
  | 'reschedule'
  | 'faq'
  | 'complaint'
  | 'human'
  | 'details'
  | 'unsupported-language'
  | 'unknown'

export const INTENT_LABELS: Record<Intent, string> = {
  greeting: 'Greeting',
  status: 'Application status',
  'missing-documents': 'Missing documents',
  reschedule: 'Rescheduling',
  faq: 'General question',
  complaint: 'Complaint',
  human: 'Wants a person',
  details: 'Customer details',
  'unsupported-language': 'Arabic (not supported yet)',
  unknown: 'Not understood',
}

export interface Understanding {
  intent: Intent
  /** 0..1, or null when the intent is a fallback and a number would mislead. */
  confidence: number | null
  ref?: string
  name?: string
  urgent: boolean
  frustrated: boolean
}

const PATTERNS = {
  human: /\b(person|human|real agent|speak to|talk to|someone)\b/g,
  complaint: /\b(late|delay(ed)?|unacceptable|angry|worst|complain(t)?|terrible|ridiculous|still not|too long|weeks)\b/g,
  reschedule: /\b(reschedul\w*|appointment|another slot|move my|change (the )?(date|time))\b/g,
  missing: /\b(missing|which documents?|upload|what (else )?do you need)\b/g,
  status: /\b(status|where is|approved|ready|progress|any news|update on)\b/g,
}
const GREETING = /^(hi|hello|hey|good (morning|afternoon|evening))\b/
const URGENT = /\b(fly|flight|travel\w*|tomorrow|urgent|asap|saturday|in (2|two) days)\b/
const FRUSTRATED = /unacceptable|angry|worst|terrible|ridiculous|still not|!/
const ARABIC = /[؀-ۿ]/
const REF = /\bBVS[-\s]?(\d{5})\b/i
const NAME = [/(?:my name is|i am|i'm|this is)\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)+)/, /^([A-Z][a-z]+\s[A-Z][a-z]+)\s*[,.]/]

const hits = (pattern: RegExp, text: string) => text.match(pattern)?.length ?? 0

function confidenceFor(evidence: number, hasRef: boolean): number {
  return Math.min(0.97, 0.78 + 0.06 * evidence + (hasRef ? 0.03 : 0))
}

function pickIntent(text: string, hasRef: boolean): { intent: Intent; evidence: number } {
  const counts = Object.fromEntries(
    Object.entries(PATTERNS).map(([key, pattern]) => [key, hits(pattern, text)]),
  ) as Record<keyof typeof PATTERNS, number>
  const faq = matchFaq(text)

  if (counts.human) return { intent: 'human', evidence: counts.human }
  if (counts.complaint) return { intent: 'complaint', evidence: counts.complaint }
  if (counts.reschedule) return { intent: 'reschedule', evidence: counts.reschedule }
  // A clear FAQ question ("what do I need for degree attestation") beats the
  // generic "missing documents" reading when no application is named.
  if (faq && faq.score >= 2 && !hasRef) return { intent: 'faq', evidence: faq.score }
  if (counts.missing) return { intent: 'missing-documents', evidence: counts.missing }
  if (counts.status) return { intent: 'status', evidence: counts.status }
  if (faq) return { intent: 'faq', evidence: faq.score }
  if (hasRef) return { intent: 'details', evidence: 1 }
  if (GREETING.test(text)) return { intent: 'greeting', evidence: 2 }
  return { intent: 'unknown', evidence: 0 }
}

export function understand(message: string): Understanding {
  const text = message.toLowerCase()
  const refMatch = message.match(REF)
  const ref = refMatch ? `BVS-${refMatch[1]}` : undefined
  const name = NAME.map((pattern) => message.match(pattern)?.[1]).find(Boolean)
  const signals = { ref, name, urgent: URGENT.test(text), frustrated: FRUSTRATED.test(text) }

  if (ARABIC.test(message)) return { intent: 'unsupported-language', confidence: null, ...signals }

  const { intent, evidence } = pickIntent(text, Boolean(ref))
  const confidence = intent === 'unknown' ? null : confidenceFor(evidence, Boolean(ref))
  return { intent, confidence, ...signals }
}

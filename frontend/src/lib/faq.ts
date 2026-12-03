// Finds the FAQ entry that best fits a question, by keyword overlap.
// Simple on purpose: the real version will use retrieval over the knowledge base.
import { FAQ, type FaqEntry } from '../data/faq'

export interface FaqMatch {
  entry: FaqEntry
  /** Keyword points; single words count 1, phrases count 2. */
  score: number
}

function scoreEntry(entry: FaqEntry, text: string): number {
  return entry.keywords.reduce((total, keyword) => {
    if (!text.includes(keyword)) return total
    return total + (keyword.includes(' ') ? 2 : 1)
  }, 0)
}

export function matchFaq(question: string): FaqMatch | null {
  const text = question.toLowerCase()
  let best: FaqMatch | null = null
  for (const entry of FAQ) {
    const score = scoreEntry(entry, text)
    if (score > 0 && (!best || score > best.score)) best = { entry, score }
  }
  return best
}

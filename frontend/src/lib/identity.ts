// Works out which application the chat is about, without ever mixing two
// customers: a reference only "sticks" if the name on it matches.
import type { Application, ChatMemory } from '../store/types'
import type { Understanding } from './understand'

export type IdentityProblem = 'not-found' | 'name-mismatch'

export interface Identity {
  memory: ChatMemory
  application?: Application
  problem?: IdentityProblem
  /** The reference the customer just typed, if any. */
  askedRef?: string
}

const sameName = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

export function resolveIdentity(
  memory: ChatMemory,
  understanding: Understanding,
  applications: Readonly<Record<string, Application>>,
): Identity {
  const name = understanding.name ?? memory.name
  const withName: ChatMemory = { ...memory, name }
  const askedRef = understanding.ref

  if (askedRef) {
    const app = applications[askedRef]
    if (!app) return { memory: withName, problem: 'not-found', askedRef, application: lookup(withName, applications) }
    if (name && !sameName(name, app.name)) {
      return { memory: withName, problem: 'name-mismatch', askedRef, application: lookup(withName, applications) }
    }
    return { memory: { ...withName, ref: askedRef }, application: app, askedRef }
  }
  return { memory: withName, application: lookup(withName, applications) }
}

function lookup(memory: ChatMemory, applications: Readonly<Record<string, Application>>) {
  return memory.ref ? applications[memory.ref] : undefined
}

// Time and ids for things created in the browser. Kept here so logic stays pure.

export function clockTime(date: Date = new Date()): string {
  return date.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
}

export function newId(): string {
  return crypto.randomUUID()
}

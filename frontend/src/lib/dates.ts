// Date helpers. Document dates are ISO strings (YYYY-MM-DD), compared in UTC.

export function formatDate(iso: string): string {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

export function isBefore(iso: string, today: Date): boolean {
  return new Date(`${iso}T00:00:00Z`).getTime() < today.getTime()
}

import { useEffect, useState } from 'react'

type HealthState =
  | { kind: 'loading' }
  | { kind: 'ok'; body: unknown }
  | { kind: 'error'; message: string }

async function fetchHealth(): Promise<unknown> {
  const response = await fetch('/api/health')
  if (!response.ok) {
    throw new Error(`Backend responded with HTTP ${response.status}`)
  }
  return response.json()
}

function App() {
  const [health, setHealth] = useState<HealthState>({ kind: 'loading' })

  useEffect(() => {
    fetchHealth()
      .then((body) => setHealth({ kind: 'ok', body }))
      .catch((error: unknown) =>
        setHealth({
          kind: 'error',
          message: error instanceof Error ? error.message : 'Could not reach the backend',
        }),
      )
  }, [])

  return (
    <main className="page">
      <h1>BVS Global – AI Contact Centre</h1>
      <p className="subtitle">Prototype frontend</p>

      <section className="card">
        <h2>Backend status</h2>
        {health.kind === 'loading' && <p>Checking…</p>}
        {health.kind === 'ok' && (
          <>
            <p className="ok">● Connected</p>
            <pre>{JSON.stringify(health.body, null, 2)}</pre>
          </>
        )}
        {health.kind === 'error' && <p className="error">● {health.message}</p>}
      </section>

      <footer>Prototype built for the BVS Global assessment — not an official BVS service.</footer>
    </main>
  )
}

export default App

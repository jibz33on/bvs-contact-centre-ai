# Frontend

React 19 + Vite + TypeScript (strict). Talks to the backend only through `/api/...`.

## Run locally

```bash
npm install
npm run dev -- --port 5180
```

Open http://localhost:5180. In development, Vite forwards `/api/*` unchanged to the FastAPI backend
(default `http://127.0.0.1:8000`). Point it elsewhere with `VITE_API_TARGET`:

```bash
VITE_API_TARGET=http://127.0.0.1:9000 npm run dev
```

## Checks

```bash
npm run build   # type-check + production build
npm run lint    # oxlint
```
